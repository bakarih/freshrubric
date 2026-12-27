# ADR-0009: The search index

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0001b](0001-reality-grounding-layer.md#adr-0001b-storage-and-indexing-blob-storage--azure-ai-search-indexer) (an Azure AI Search indexer reads Blob Storage), [ADR-0007](0007-storage-layout-and-local-pipeline.md), [ADR-0008](0008-azure-foundation.md).
- **Amends:** the timing in [ADR-0008d](0008-azure-foundation.md#adr-0008d-cost-limits), and what M5 covers.
- **Amended by:** [ADR-0012](0012-hosted-retrieval.md). The indexer runs every night on a schedule of its own.

## Context

M5 makes the stored postings searchable. Hybrid search, by words and by meaning, needs an Azure OpenAI embedding model to turn each posting into a vector. ADR-0008d says the automatic spending shutoff has to exist before the first Azure OpenAI call.

What was measured on the 1,567 stored postings on 2026-12-25:

- They take 24.4 MB. The HTML copy of the descriptions is 12.7 MB of that, and the plain text 10.5 MB. The free search tier holds 50 MB.
- The median description is 6,154 characters, and 95% are under 10,073.
- 285 postings repeat a title at the same company, often one job in several cities.

What Microsoft's docs say, read the same day:

- The free search tier has no managed identity, so it needs a key to reach Azure OpenAI, as it does for storage.
- The embedding skill fails on text over 8,000 tokens.
- A closed-job rule has to be in place before the indexer's first run.
- Indexes, data sources, skillsets and indexers are managed through the search service's own API. The docs don't describe a way to do it in Bicep.

A free trial has an embedding quota for `text-embedding-3-small`, checked in the subscription itself.

## Decision

### ADR-0009a: Hybrid search now, while the trial limits spending

Postings get vectors at M5, using `text-embedding-3-small`. This amends ADR-0008d: **embeddings may be used before the automatic shutoff exists, but only while the subscription is a free trial with its spending limit on.** That limit stops all spending, which is the shutoff's job. The shutoff has to work before the subscription becomes pay-as-you-go, and it stays the first piece of M6.

Embedding every posting once should cost a few cents. The deployment is capped at 200,000 tokens a minute, a fifth of what the trial allows.

Word search alone until M6 was the main alternative. It would have kept ADR-0008d as it was, but missed postings that use different words for the same work.

### ADR-0009b: One entry per posting

An entry holds the posting's id, title, company, board, department, team, locations, workplace and employment type, dates, link, description text and company-about text. It leaves out the HTML copy. Pay can be added later without rebuilding the index.

- **The vector covers the title, the company and the first 7,500 characters of the description.** That's all of most postings, and it stays under the token limit even in Japanese, which uses far more tokens per character. Word search covers the whole description. Splitting postings into several entries was the alternative. It takes more space and makes citations less direct.
- **Vectors have 512 numbers instead of 1,536, and only one copy is kept.** That's about 3 MB instead of 19, which leaves room for more companies.

### ADR-0009c: Closed jobs leave search

The indexer treats `closed=true` in a blob's metadata as deleted (ADR-0007b), from its first run. A reopened job comes back.

### ADR-0009d: Definitions live in code, set up by a command

The index, data source, skillset and indexer are defined in `src/freshrubric/search/`, using **`azure-search-documents`**, Microsoft's library and a new runtime dependency.

| Command | What it does |
|---|---|
| `freshrubric index setup` | Creates or updates the definitions. Safe to repeat |
| `freshrubric index run` | Processes new and changed postings, waits, and reports counts and errors |
| `freshrubric search "..."` | Prints the best matching open jobs |

The indexer has no schedule of its own. M7 decides what runs it.

### ADR-0009e: Two keys, held only inside Azure

The search service holds the storage key (ADR-0008b) and an Azure OpenAI key. `index setup` reads both with the user's Azure sign-in and passes them straight to the search service. They're never printed, saved to a file, or put in the repo or CI. People and code still sign in to search with roles.

### ADR-0009f: Tested with a fake, then for real

Azure AI Search has no local emulator, so unit tests use a fake (ADR-0001e). The real index is checked by hand at M5 and by the nightly run from M8.

### ADR-0009g: Careers pages get their own milestone

The careers-page fetch (ADR-0001h) moves from M5 to a new M5b, planned separately. It stays in v1.

## Consequences

- Every search by meaning also makes a small Azure OpenAI call, to turn the question into a vector.
- **Upgrading to pay-as-you-go is blocked on the shutoff.** The trial ends around 2027-01-24.
- If either key is changed in Azure, `index setup` has to run again.
- Changing the vector model or size means rebuilding the index and embedding every posting again.
- Near-duplicate postings can crowd the results. M6 decides whether to group them.

## Later notes

**2026-12-25, first build:** all 1,567 open postings were indexed in one run of about 9 minutes, with no failures. The ids in the index and in storage matched exactly.

- **Size:** Azure reports 15.1 MB of storage and a vector index of 9.9 MB, against the 50 MB limit. The 3 MB of vectors estimated above was too low.
- **The token cap sets the pace,** at about 120 postings a minute. A list of companies several times longer would take more than one run.
- **Runs need a gap.** The free tier refuses a third run within 3 minutes. `index run` waits.
- **Azure rechecks postings changed in the 30 seconds before the last run,** so a run right after another can process a few again.
- **The stored keys stay hidden.** Reading a definition back shows `<redacted>` or nothing, even to someone who manages the service.
- **Near-duplicates do crowd results.** Across five common searches, 18 of the 50 top-ten places repeated a title at the same company. Grouping them is an M6 decision.
