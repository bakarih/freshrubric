// The Azure foundation (ADR-0008): one resource group, what's in it, and a budget.
targetScope = 'subscription'

@description('Names the environment, and everything in it.')
param environmentName string = 'dev'

@description('Has to support Flex Consumption as well as AI Search (ADR-0008a).')
param location string = 'centralus'

@description('The Entra object id of the person who may use the stored files and the search service.')
@minLength(36)
@maxLength(36)
param userId string

@description('Where budget alerts are sent.')
@minLength(3)
param alertEmail string

@description('The monthly budget, in the billing currency.')
param budgetAmount int = 20

@description('The first of the month the budget is created in. Azure refuses an earlier month.')
param budgetStartDate string

@description('Tokens each model may use in 24 hours before every model is paused (ADR-0010a).')
param dailyTokenLimits object = {
  'text-embedding-3-small': 3000000
  'gpt-5.4-mini': 500000
}

var tags = {
  application: 'freshrubric'
  environment: environmentName
}

resource group 'Microsoft.Resources/resourceGroups@2025-04-01' = {
  name: 'rg-freshrubric-${environmentName}'
  location: location
  tags: tags
}

module resources 'resources.bicep' = {
  name: 'freshrubric-resources'
  scope: group
  params: {
    location: location
    userId: userId
    tags: tags
  }
}

module shutoff 'shutoff.bicep' = {
  name: 'freshrubric-shutoff'
  scope: group
  params: {
    location: location
    tags: tags
    openAiAccountName: resources.outputs.openAiAccountName
    dailyTokenLimits: dailyTokenLimits
    alertEmail: alertEmail
  }
}

module app 'app.bicep' = {
  name: 'freshrubric-app'
  scope: group
  params: {
    location: location
    tags: tags
    postingsAccountName: resources.outputs.storageAccountName
    searchServiceName: resources.outputs.searchServiceName
    insightsName: resources.outputs.insightsName
    emailGroupId: shutoff.outputs.emailGroupId
  }
}

// Cost data is up to a day late, so this is only the shutoff's backup (ADR-0010a).
resource budget 'Microsoft.Consumption/budgets@2026-06-01' = {
  name: 'freshrubric-${environmentName}'
  properties: {
    category: 'Cost'
    amount: budgetAmount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: budgetStartDate
    }
    notifications: {
      half: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        thresholdType: 'Actual'
        threshold: 50
        contactEmails: [alertEmail]
      }
      most: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        thresholdType: 'Actual'
        threshold: 80
        contactEmails: [alertEmail]
      }
      all: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        thresholdType: 'Actual'
        threshold: 100
        contactEmails: [alertEmail]
        contactGroups: [shutoff.outputs.pauseGroupId]
      }
    }
  }
}

@description('Set AZURE_STORAGE_ACCOUNT_URL to this for `freshrubric ingest --blob`.')
output storageAccountUrl string = resources.outputs.storageAccountUrl

@description('Set AZURE_SEARCH_URL to this for `freshrubric search` and `freshrubric index`.')
output searchUrl string = resources.outputs.searchUrl

@description('Set AZURE_STORAGE_ACCOUNT_ID to this for `freshrubric index setup`.')
output storageAccountId string = resources.outputs.storageAccountId

@description('Set AZURE_OPENAI_ACCOUNT_ID to this for `freshrubric index setup`.')
output openAiAccountId string = resources.outputs.openAiAccountId

@description('Set AZURE_OPENAI_URL to this for `freshrubric generate` and `freshrubric eval`.')
output openAiUrl string = resources.outputs.openAiUrl

@description('The hosted lookup, for publishing code and making access keys.')
output appName string = app.outputs.name

@description('Where the hosted lookup answers.')
output appUrl string = app.outputs.url
