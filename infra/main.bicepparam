using 'main.bicep'

// Personal values come from the environment, because this repo is public (ADR-0008e).
param userId = readEnvironmentVariable('FRESHRUBRIC_USER_ID')
param alertEmail = readEnvironmentVariable('FRESHRUBRIC_ALERT_EMAIL')

// Only change this when creating the budget again, such as after deleting everything.
param budgetStartDate = '2026-12-01T00:00:00Z'
