# ADR-0008: The Azure foundation

- **Status:** Accepted. Shutoff timing amended by [ADR-0009](0009-search-index.md).
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0001](0001-reality-grounding-layer.md) (b, e and g), [ADR-0007](0007-storage-layout-and-local-pipeline.md).
- **Amends:** the timing of ADR-0001g's automatic shutoff, and when ADR-0003f's Bicep check runs.

## Context

M4 creates freshrubric's first real Azure resources: storage, search and monitoring. The account is an Azure free trial, which has a hard spending stop and lasts 30 days. After that it has to be pay-as-you-go, which has no hard stop.

What Microsoft's docs say, read on 2026-12-25:

- **AI Search, Free tier:** 50 MB and 3 indexes. One service per subscription. No managed identity, so the service can't connect to other services without a key. It can't be upgraded in place. Callers can sign in with Microsoft Entra roles, and API keys can be turned off.
- **Owning a subscription doesn't give access to blob data** through Entra. That takes a data role, such as Storage Blob Data Contributor.
- **Budgets only send notifications.** Cost data on pay-as-you-go can be up to 72 hours old.
- **Azure OpenAI on a free trial** has fixed quotas that can't be raised. Its main chat model, `gpt-4.1-mini`, is deprecated, and new customers can't deploy it. `gpt-5-mini` has a quota of 0.

## Decision

### ADR-0008a: One environment, defined in Bicep

Everything lives in one resource group, `rg-freshrubric-dev`, described by the files in `infra/`. A second environment would need a second subscription, because of the limit on free search services. The environment name and region are parameters, so adding one later doesn't mean rewriting the templates.

The default region is **Central US**. AI Search, storage and the likely Azure OpenAI models are available there. It also has to support Flex Consumption (ADR-0004), which is checked with `az functionapp list-flexconsumption-locations` before the first deployment. The fallback is South Central US.

### ADR-0008b: Free search, with a storage key inside Azure

AI Search runs on the **Free** tier (ADR-0001g). At M5 its indexer connects to Blob Storage with the storage account's key, because the tier has no managed identity. The key is held only in the search service's own connection settings, never in the repo, a parameter file or CI.

Two alternatives were turned down. Pushing documents from freshrubric's own code needs no key, but it reverses ADR-0001b and adds indexing code to maintain. The Basic tier supports managed identity, but costs several times the monthly budget.

So the storage account has to keep shared-key access on. Nothing else uses it.

### ADR-0008c: People and code sign in with Entra roles

- **freshrubric's own code never uses a storage key against real Azure.** It signs in through **`azure-identity`**, a new runtime dependency. On a developer's machine that means their `az login`, and only that: the command doesn't look for other sign-ins on the machine, which could belong to a different account. In Azure it will mean the app's managed identity.
- **`freshrubric ingest --blob`** takes the account's address from `AZURE_STORAGE_ACCOUNT_URL`. `AZURE_STORAGE_CONNECTION_STRING` stays, for Azurite.
- **The deployer gets one data role,** Storage Blob Data Contributor, on this storage account only.
- **AI Search has API keys turned off,** so every caller needs a role.

### ADR-0008d: Cost limits

- **Free or near-free tiers only,** as in ADR-0001g. Logs have a daily cap that keeps them inside the free 5 GB a month.
- **A $20 monthly budget** emails at 50%, 80% and 100%.
- **The automatic shutoff moves from M7 to M6** and has to work before the first Azure OpenAI call. ADR-0001g's design doesn't change, only the timing: once the account is pay-as-you-go, nothing else would stop a runaway bill.

*Amended by [ADR-0009a](0009-search-index.md#adr-0009a-hybrid-search-now-while-the-trial-limits-spending): embeddings may be used before the shutoff exists, but only while the free trial's spending limit is on. Amended by [ADR-0010](0010-spending-shutoff.md): a daily token limit is the main trigger, and the models are paused.*

### ADR-0008e: Deployments are previewed, then approved

Until M8, deployments run from the maintainer's machine. Each one is previewed with `what-if` and goes ahead only after the maintainer approves that preview. CI has no Azure access.

The repo is public, so it holds no email address, user id, subscription id or resource name. The templates read personal values from environment variables at deploy time.

### ADR-0008f: CI builds and lints Bicep on every PR

The required `check` job builds and lints the templates, with lint rules set to fail the build. ADR-0003f planned this only for PRs that touch infrastructure. A required check that sometimes doesn't run would block merging, and this one takes seconds. It needs no Azure sign-in.

## Consequences

- The whole setup can be removed and rebuilt from the repo.
- **M6 needs a pay-as-you-go subscription** and a new choice of chat model.
- Anyone who gets the storage key can read and write everything in the account. That's the price of the free search tier. If search ever moves to Basic, shared-key access should be turned off.
- The free tier's 50 MB may be tight once postings have vectors. M5 planning starts by measuring that.
- Moving from the free tier to a paid one means creating a new search service and indexing again.

## Later notes

- **2026-12-25, first deployment:** Central US supports Flex Consumption, and Azure accepted the budget on a free trial, which the docs hadn't confirmed. The deployment took about 4 minutes.
- **2026-12-25, first real run:** saving 1,567 postings took 112 seconds, because each one is a separate request. A second run, with nothing changed, took 10 seconds and rewrote no postings. M7's time limit has to allow for a first run, or one where many postings changed.
- **2026-12-25, size:** the normalized postings take 24.5 MB, half of the free search tier's 50 MB before any vectors.
