# Azure infrastructure

freshrubric's Azure resources, described in Bicep. The reasons are in [ADR-0008](../docs/adr/0008-azure-foundation.md).

| File | What it holds |
|---|---|
| `main.bicep` | The resource group and the monthly budget |
| `resources.bicep` | Storage, AI Search, Azure OpenAI for embeddings, logs, and the deployer's roles |
| `main.bicepparam` | Settings. Personal values are read from the environment |
| `bicepconfig.json` | Lint rules, set to fail the build |

## Before you start

You need the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), and to be an Owner of the subscription. A subscription can hold only one free AI Search service.

```bash
az login
az account show --query "{subscription: name, user: user.name}"
export FRESHRUBRIC_USER_ID=$(az ad signed-in-user show --query id --output tsv)
export FRESHRUBRIC_ALERT_EMAIL=you@example.com
```

If you're creating the budget for the first time, set `budgetStartDate` in `main.bicepparam` to the first of the current month.

## Preview

Changes nothing. Read it before every deployment. Once everything exists, it still lists some properties as `Delete` or `Create`: those are defaults that Azure fills in, not real changes. Look for whole resources being created or deleted.

```bash
az deployment sub what-if --name freshrubric --location centralus --parameters infra/main.bicepparam
```

## Deploy

```bash
az deployment sub create --name freshrubric --location centralus --parameters infra/main.bicepparam
```

The first deployment took about 4 minutes. The roles can take up to 10 minutes to start working, sometimes longer. Then save real postings to it:

```bash
export AZURE_STORAGE_ACCOUNT_URL=$(az deployment sub show --name freshrubric --query properties.outputs.storageAccountUrl.value --output tsv)
uv run freshrubric ingest --blob
```

## Remove everything

Deletes all stored postings as well.

```bash
az group delete --name rg-freshrubric-dev
az consumption budget delete --budget-name freshrubric-dev
```
