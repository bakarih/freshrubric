// Everything inside the resource group (ADR-0008).
param location string
param userId string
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
  name: guid(storage.id, userId, storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: userId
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

// Owning the subscription doesn't allow either of these without an API key.
var searchRoles = {
  // Create and run indexes.
  searchServiceContributor: '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  // Search them.
  searchIndexDataReader: '1407120a-92aa-4202-b7e9-c0e197c71c8f'
}

resource searchUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for role in items(searchRoles): {
    name: guid(search.id, userId, role.value)
    scope: search
    properties: {
      principalId: userId
      principalType: 'User'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', role.value)
    }
  }
]

// Turns postings and searches into vectors (ADR-0009a). Every deployment here
// needs a daily limit in main.bicep (ADR-0010a).
resource openAi 'Microsoft.CognitiveServices/accounts@2026-11-01' = {
  name: 'oai-${suffix}'
  location: location
  tags: tags
  kind: 'OpenAI'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: 'oai-${suffix}'
    // The free search tier can only call it with a key (ADR-0009e).
    disableLocalAuth: false
    publicNetworkAccess: 'Enabled'
  }

  resource embeddings 'deployments' = {
    name: 'text-embedding-3-small'
    sku: {
      name: 'GlobalStandard'
      // Thousands of tokens a minute. Kept low on purpose (ADR-0001g).
      capacity: 200
    }
    properties: {
      model: {
        format: 'OpenAI'
        name: 'text-embedding-3-small'
        version: '1'
      }
      // Vectors from different versions can't be compared.
      versionUpgradeOption: 'NoAutoUpgrade'
      // So deploying resumes a model that the shutoff paused (ADR-0010b).
      deploymentState: 'Running'
    }
  }

  // Writes the content (ADR-0011a). MODEL in src/freshrubric/generate/writer.py.
  resource chat 'deployments' = {
    name: 'gpt-5.4-mini'
    sku: {
      // Runs only in US data centers. New subscriptions had no quota for the global
      // type, which costs 10% less.
      name: 'DataZoneStandard'
      // Thousands of tokens a minute (ADR-0010a).
      capacity: 50
    }
    properties: {
      model: {
        format: 'OpenAI'
        name: 'gpt-5.4-mini'
        version: '2026-03-17'
      }
      versionUpgradeOption: 'OnceCurrentVersionExpired'
      deploymentState: 'Running'
    }
    // An account refuses changes while another is under way.
    dependsOn: [embeddings]
  }
}

// Lets you call the models with your sign-in, without a key (ADR-0011a).
var cognitiveServicesOpenAiUser = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

resource openAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openAi.id, userId, cognitiveServicesOpenAiUser)
  scope: openAi
  properties: {
    principalId: userId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUser)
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

output storageAccountName string = storage.name
output storageAccountUrl string = storage.properties.primaryEndpoints.blob
output storageAccountId string = storage.id
output searchServiceName string = search.name
output searchUrl string = search.properties.endpoint
output openAiAccountId string = openAi.id
output openAiAccountName string = openAi.name
output openAiUrl string = openAi.properties.endpoint
output insightsName string = insights.name
