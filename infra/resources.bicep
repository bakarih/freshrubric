// Everything inside the resource group (ADR-0008).
param location string
param storageUserId string
param tags object

// Storage and search names are unique across all of Azure, so they get a suffix.
var suffix = uniqueString(resourceGroup().id)

resource storage 'Microsoft.Storage/storageAccounts@2026-09-01' = {
  name: 'st${suffix}'
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    // Only the free search tier needs the key (ADR-0008b). freshrubric never uses it.
    allowSharedKeyAccess: true
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }

  resource blobs 'blobServices' = {
    name: 'default'
    properties: {
      deleteRetentionPolicy: {
        enabled: true
        days: 7
      }
      containerDeleteRetentionPolicy: {
        enabled: true
        days: 7
      }
    }

    // DEFAULT_CONTAINER in src/freshrubric/storage/blob.py.
    resource container 'containers' = {
      name: 'freshrubric'
      properties: {
        publicAccess: 'None'
      }
    }
  }
}

// Owning the subscription doesn't give access to the files, so this does (ADR-0008c).
var storageBlobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'

resource storageUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, storageUserId, storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: storageUserId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributor)
  }
}

resource search 'Microsoft.Search/searchServices@2026-11-01' = {
  name: 'srch-${suffix}'
  location: location
  tags: tags
  sku: {
    name: 'free'
  }
  properties: {
    // No API keys: every caller needs an Entra role (ADR-0008c).
    disableLocalAuth: true
    hostingMode: 'Default'
    partitionCount: 1
    replicaCount: 1
  }
}

resource logs 'Microsoft.OperationalInsights/workspaces@2026-03-01' = {
  name: 'log-${suffix}'
  location: location
  tags: tags
  properties: {
    retentionInDays: 30
    sku: {
      name: 'PerGB2018'
    }
    workspaceCapping: {
      // 31 days of this is just under the free 5 GB a month (ADR-0008d).
      dailyQuotaGb: json('0.16')
    }
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-${suffix}'
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
  }
}

output storageAccountUrl string = storage.properties.primaryEndpoints.blob
