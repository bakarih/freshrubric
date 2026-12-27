// Pauses every AI model when too many tokens are used in a day, or the monthly
// budget runs out (ADR-0010).
param location string
param tags object
param openAiAccountName string

@description('Tokens each model deployment may use in 24 hours, by deployment name.')
param dailyTokenLimits object

param alertEmail string

resource openAi 'Microsoft.CognitiveServices/accounts@2026-11-01' existing = {
  name: openAiAccountName
}

var deploymentsUrl = '${environment().resourceManager}${substring(openAi.id, 1)}/deployments'
var apiVersion = '2026-11-01'
var signIn = {
  type: 'ManagedServiceIdentity'
  audience: environment().resourceManager
}

resource pauseModels 'Microsoft.Logic/workflows@2019-05-01' = {
  name: 'logic-pause-models'
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        alert: {
          type: 'Request'
          kind: 'Http'
          inputs: {
            schema: {}
          }
        }
      }
      actions: {
        listModels: {
          type: 'Http'
          runAfter: {}
          inputs: {
            method: 'GET'
            uri: '${deploymentsUrl}?api-version=${apiVersion}'
            authentication: signIn
          }
        }
        pauseEach: {
          type: 'Foreach'
          runAfter: {
            listModels: ['Succeeded']
          }
          foreach: '@body(\'listModels\')?[\'value\']'
          // One at a time: an account refuses changes while another is under way.
          runtimeConfiguration: {
            concurrency: {
              repetitions: 1
            }
          }
          actions: {
            pause: {
              type: 'Http'
              inputs: {
                method: 'PUT'
                uri: '${deploymentsUrl}/@{items(\'pauseEach\')?[\'name\']}?api-version=${apiVersion}'
                authentication: signIn
                body: {
                  sku: '@items(\'pauseEach\')?[\'sku\']'
                  properties: {
                    model: '@items(\'pauseEach\')?[\'properties\']?[\'model\']'
                    versionUpgradeOption: '@items(\'pauseEach\')?[\'properties\']?[\'versionUpgradeOption\']'
                    deploymentState: 'Paused'
                  }
                }
                retryPolicy: {
                  type: 'fixed'
                  count: 10
                  interval: 'PT20S'
                }
              }
            }
          }
        }
      }
    }
  }
}

// Azure's own roles that can pause a model can also call it (ADR-0010c).
resource modelPauser 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'model-pauser')
  properties: {
    roleName: 'freshrubric model pauser (${resourceGroup().name})'
    description: 'Read and change model deployments. Can\'t call the models.'
    type: 'CustomRole'
    assignableScopes: [resourceGroup().id]
    permissions: [
      {
        actions: [
          'Microsoft.CognitiveServices/accounts/deployments/read'
          'Microsoft.CognitiveServices/accounts/deployments/write'
        ]
      }
    ]
  }
}

resource mayPause 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openAi.id, pauseModels.id, modelPauser.id)
  scope: openAi
  properties: {
    principalId: pauseModels.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: modelPauser.id
  }
}

resource shutoff 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-shutoff'
  location: 'global'
  tags: tags
  properties: {
    enabled: true
    groupShortName: 'shutoff'
    logicAppReceivers: [
      {
        name: 'pause-models'
        resourceId: pauseModels.id
        // Works like a password, so it's never an output (ADR-0010c).
        callbackUrl: listCallbackUrl('${pauseModels.id}/triggers/alert', '2019-05-01').value
        useCommonAlertSchema: true
      }
    ]
  }
}

resource notice 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-shutoff-email'
  location: 'global'
  tags: tags
  properties: {
    enabled: true
    groupShortName: 'shutoffmail'
    emailReceivers: [
      {
        name: 'maintainer'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

// Two alerts for each limit, because one can't both repeat the pause and email
// only once.
var alerts = flatten(map(items(dailyTokenLimits), limit => [
  {
    // Fires every 5 to 10 minutes while over the limit, so resuming early doesn't
    // stick (ADR-0010b).
    name: 'alert-tokens-${limit.key}'
    limit: limit
    once: false
  }
  {
    name: 'alert-tokens-${limit.key}-email'
    limit: limit
    once: true
  }
]))

resource tooManyTokens 'Microsoft.Insights/metricAlerts@2018-03-01' = [
  for alert in alerts: {
    name: alert.name
    location: 'global'
    tags: tags
    properties: {
      description: '${alert.limit.key} used more than ${alert.limit.value} tokens in 24 hours, so every AI model is being paused. infra/README.md says how to resume them.'
      enabled: true
      severity: 1
      scopes: [openAi.id]
      evaluationFrequency: 'PT5M'
      windowSize: 'P1D'
      autoMitigate: alert.once
      criteria: {
        'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
        allOf: [
          {
            criterionType: 'StaticThresholdCriterion'
            name: 'tokens'
            metricNamespace: 'Microsoft.CognitiveServices/accounts'
            metricName: 'TokenTransaction'
            timeAggregation: 'Total'
            operator: 'GreaterThan'
            threshold: alert.limit.value
            dimensions: [
              {
                name: 'ModelDeploymentName'
                operator: 'Include'
                values: [alert.limit.key]
              }
            ]
          }
        ]
      }
      actions: [
        {
          actionGroupId: alert.once ? notice.id : shutoff.id
        }
      ]
    }
  }
]

output pauseGroupId string = shutoff.id
output emailGroupId string = notice.id
