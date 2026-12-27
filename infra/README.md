# Azure infrastructure

freshrubric's Azure resources, described in Bicep. The reasons are in [ADR-0008](../docs/adr/0008-azure-foundation.md), and [ADR-0010](../docs/adr/0010-spending-shutoff.md) for the shutoff.

| File | What it holds |
|---|---|
| `main.bicep` | The resource group, the monthly budget and the daily token limits |
| `resources.bicep` | Storage, AI Search, Azure OpenAI for embeddings, logs, and the deployer's roles |
| `shutoff.bicep` | Pauses every AI model when a daily token limit or the budget is reached |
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

## Build the search index

`index setup` reads the storage key and the Azure OpenAI key with your sign-in and hands them to the search service. It doesn't show or save them. Run it once, and again if either key changes.

```bash
export AZURE_SEARCH_URL=$(az deployment sub show --name freshrubric --query properties.outputs.searchUrl.value --output tsv)
export AZURE_STORAGE_ACCOUNT_ID=$(az deployment sub show --name freshrubric --query properties.outputs.storageAccountId.value --output tsv)
export AZURE_OPENAI_ACCOUNT_ID=$(az deployment sub show --name freshrubric --query properties.outputs.openAiAccountId.value --output tsv)
uv run freshrubric index setup
```

After each `ingest`, index what changed. The free search tier wants about 3 minutes between runs, so this may wait before it starts.

```bash
uv run freshrubric index run
```

Then search the open jobs:

```bash
uv run freshrubric search "backend engineer"
```

## Generate

This costs a little each time.

```bash
export AZURE_OPENAI_URL=$(az deployment sub show --name freshrubric --query properties.outputs.openAiUrl.value --output tsv)
uv run freshrubric generate job-description "backend engineer"
```

## If the models get paused

An email says which limit was reached. Searching and indexing fail until the models are resumed.

1. Find out what used the tokens. Only `index run`, `search`, `generate` and `eval` should.
2. Wait until the last 24 hours are back under the limit. Before that, the alert pauses the models again.
3. Deploy again, as above. That resumes them. The chat model can take 15 minutes to answer every call again, and about as long to stop after a pause.

To see whether they're paused:

```bash
az rest --method get --url "https://management.azure.com$AZURE_OPENAI_ACCOUNT_ID/deployments?api-version=2026-11-01" --query "value[].{model: name, state: properties.deploymentState}" --output table
```

## Remove everything

Deletes all stored postings as well.

```bash
az group delete --name rg-freshrubric-dev
az consumption budget delete --budget-name freshrubric-dev
```

## Leave a company out

This takes a company's postings out of search the same day, and deletes its saved files a day or two later (ADR-0007h).

1. In `src/freshrubric/seeds.toml`, add `left_out = true` to the company's entry, and merge that. Keep the entry.
2. If the lookup service is published, publish it again from the new `main`. Its nightly refresh uses the list it was published with, so the old one would bring the company back.
3. Close the postings, then drop them from the index:

   ```bash
   uv run freshrubric ingest --blob --only <board_token>
   uv run freshrubric index run
   ```

4. Check that nothing is left. This should find no matching jobs:

   ```bash
   uv run freshrubric search "engineer" --company "<company>"
   ```

The first `ingest` or nightly refresh at least 23 hours later deletes the files. Azure keeps deleted files for 7 more days, then they're gone. Don't let that second one happen before an `index run` has worked, or the postings stay in search. If it does, put the company back, run step 3, and start again.

To put a company back, remove the line and follow the same steps.
