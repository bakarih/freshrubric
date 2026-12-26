// The hosted lookup, and the only things it may reach (ADR-0012).
param location string
param tags object
param postingsAccountName string
param searchServiceName string
param insightsName string
param emailGroupId string

// Storage and app names are unique across all of Azure, so they get a suffix.
var suffix = uniqueString(resourceGroup().id)

resource postings 'Microsoft.Storage/storageAccounts@2026-09-01' existing = {
  name: postingsAccountName

  resource blobs 'blobServices' existing = {
    name: 'default'

    resource container 'containers' existing = {
      name: 'freshrubric'
    }
  }
}

resource search 'Microsoft.Search/searchServices@2026-11-01' existing = {
  name: searchServiceName
}

resource insights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: insightsName
}

// The app's own files and its access keys. They're kept away from the postings,
// because the search service holds a key to that account (ADR-0012i).
resource appStorage 'Microsoft.Storage/storageAccounts@2026-09-01' = {
  name: 'stapp${suffix}'
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }

  resource blobs 'blobServices' = {
    name: 'default'

    resource packages 'containers' = {
      name: 'packages'
      properties: {
        publicAccess: 'None'
      }
    }
  }
}

resource plan 'Microsoft.Web/serverfarms@2025-03-01' = {
  name: 'plan-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

resource app 'Microsoft.Web/sites@2025-03-01' = {
  name: 'func-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${appStorage.properties.primaryEndpoints.blob}${appStorage::blobs::packages.name}'
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      runtime: {
        name: 'python'
        version: '3.13'
      }
      scaleAndConcurrency: {
        // No copy is kept awake, and at most two run at once (ADR-0012a).
        maximumInstanceCount: 2
        instanceMemoryMB: 2048
        triggers: {
          http: {
            // The same as maxConcurrentRequests in functions/host.json. Azure's own
            // default for Python is 1, so two callers would wake two copies.
            perInstanceConcurrency: 10
          }
        }
      }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      appSettings: [
        {
          name: 'AzureWebJobsStorage__accountName'
          value: appStorage.name
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: insights.properties.ConnectionString
        }
        {
          name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING'
          value: 'Authorization=AAD'
        }
        {
          // One for each request at once. They mostly wait for the search service.
          name: 'PYTHON_THREADPOOL_THREAD_COUNT'
          value: '10'
        }
        {
          name: 'AZURE_SEARCH_URL'
          value: search.properties.endpoint
        }
        {
          name: 'AZURE_STORAGE_ACCOUNT_URL'
          value: postings.properties.primaryEndpoints.blob
        }
      ]
    }
  }

  // Code is only published with an Entra sign-in, never a password.
  resource ftp 'basicPublishingCredentialsPolicies' = {
    name: 'ftp'
    properties: {
      allow: false
    }
  }

  resource scm 'basicPublishingCredentialsPolicies' = {
    name: 'scm'
    properties: {
      allow: false
    }
  }
}

// What Functions needs for its own files: Storage Blob Data Owner.
var storageBlobDataOwner = 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'

resource ownFiles 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appStorage.id, app.id, storageBlobDataOwner)
  scope: appStorage
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataOwner)
  }
}

// Reads the record of the last refresh, and saves postings during one.
var storageBlobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'

resource savedPostings 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(postings::blobs::container.id, app.id, storageBlobDataContributor)
  scope: postings::blobs::container
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributor)
  }
}

// Searches the index. It can't change it, or run the indexer (ADR-0012e).
var searchIndexDataReader = '1407120a-92aa-4202-b7e9-c0e197c71c8f'

resource searchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, app.id, searchIndexDataReader)
  scope: search
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexDataReader)
  }
}

// Sends its logs.
var monitoringMetricsPublisher = '3913510d-42f4-4e42-8a64-420c390055eb'

resource logWriter 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(insights.id, app.id, monitoringMetricsPublisher)
  scope: insights
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', monitoringMetricsPublisher)
  }
}

// The nightly refresh only fails on its second bad night in a row, or when it can't
// use the storage account (ADR-0012f). Lookups never raise an error, so they can't
// set this off.
resource refreshFailed 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-refresh-failed'
  location: 'global'
  tags: tags
  properties: {
    description: 'The nightly refresh of the job postings is failing. infra/README.md says what to look at.'
    enabled: true
    severity: 2
    scopes: [insights.id]
    evaluationFrequency: 'PT30M'
    windowSize: 'PT1H'
    autoMitigate: true
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          criterionType: 'StaticThresholdCriterion'
          name: 'errors'
          metricNamespace: 'microsoft.insights/components'
          metricName: 'exceptions/count'
          timeAggregation: 'Count'
          operator: 'GreaterThan'
          threshold: 0
          // Azure doesn't know this metric until the app's first error.
          skipMetricValidation: true
        }
      ]
    }
    actions: [
      {
        actionGroupId: emailGroupId
      }
    ]
  }
}

output name string = app.name
output url string = 'https://${app.properties.defaultHostName}'
