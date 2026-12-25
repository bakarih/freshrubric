// The Azure foundation (ADR-0008): one resource group, what's in it, and a budget.
targetScope = 'subscription'

@description('Names the environment, and everything in it.')
param environmentName string = 'dev'

@description('Has to support Flex Consumption as well as AI Search (ADR-0008a).')
param location string = 'centralus'

@description('The Entra object id of the person who may read and write the stored files.')
@minLength(36)
@maxLength(36)
param storageUserId string

@description('Where budget alerts are sent.')
@minLength(3)
param alertEmail string

@description('The monthly budget, in the billing currency.')
param budgetAmount int = 20

@description('The first of the month the budget is created in. Azure refuses an earlier month.')
param budgetStartDate string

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
    storageUserId: storageUserId
    tags: tags
  }
}

// Sends emails only. It can't stop spending (ADR-0008d).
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
      }
    }
  }
}

@description('Set AZURE_STORAGE_ACCOUNT_URL to this for `freshrubric ingest --blob`.')
output storageAccountUrl string = resources.outputs.storageAccountUrl
