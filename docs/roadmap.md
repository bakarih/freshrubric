# Roadmap

Milestones are sequenced so work is never blocked waiting on Azure: The build work in M0–M3 needs no Azure account. Azure OpenAI no longer needs an access request for standard use, but it does need model quota in the chosen region, and a new subscription may have to request it. M0–M3 cover that lead time.

**Current status: M0 to M6 are done, except M5b.** The common `JobPosting` model and the Greenhouse, Lever and Ashby normalizers are in the repo, tested offline with a 100% coverage gate ([ADR-0005](adr/0005-posting-model-and-test-policy.md)). Clients for the three job boards fetch the companies in the seed list, and a required CI job checks one real board per provider on every PR ([ADR-0006](adr/0006-http-client-and-live-fetch.md)). `freshrubric ingest` runs them over the whole seed list and saves what changed, to a folder or to Blob Storage, tested against Azurite ([ADR-0007](adr/0007-storage-layout-and-local-pipeline.md)). The Azure foundation is deployed from Bicep, and the same command saves to it ([ADR-0008](adr/0008-azure-foundation.md)). An AI Search indexer turns the stored postings into a search index, and `freshrubric search` finds open jobs in it by words and by meaning ([ADR-0009](adr/0009-search-index.md)). An automatic shutoff pauses the AI models at a daily limit, tested on real Azure ([ADR-0010](adr/0010-spending-shutoff.md)), and `freshrubric generate job-description` writes job descriptions whose quotes are checked in code ([ADR-0011](adr/0011-grounded-generation.md)). Next is M5b, companies' own careers pages, or M7, the schedule and hosted service. Later, the eval gets more non-technical roles.

## Base pipeline (ADR-0001)

| Milestone | What | Needs | Status |
|---|---|---|---|
| M0 | Repo, license, CI skeleton; decide coding style and linting in planning; confirm Azure OpenAI quota | Nothing, except an Azure subscription for the quota check | Done (2026-12-26) |
| M1 | `JobPosting` schema + normalizers (TDD, fixtures); decisions in [ADR-0005](adr/0005-posting-model-and-test-policy.md) | Nothing | Done (2026-12-11) |
| M2 | HTTP client layer: real Greenhouse, Lever, Ashby calls; decisions in [ADR-0006](adr/0006-http-client-and-live-fetch.md) | Nothing | Done (2026-12-25) |
| M3 | Local pipeline + Azurite (Blob emulator); decisions in [ADR-0007](adr/0007-storage-layout-and-local-pipeline.md) | Nothing | Done (2026-12-25) |
| M4 | Azure foundation via Bicep (Storage, AI Search, App Insights); decisions in [ADR-0008](adr/0008-azure-foundation.md) | Azure subscription | Done (2026-12-25) |
| M5 | Search over the stored postings: AI Search indexer with vectors, with the closed-job rule set before its first run (ADR-0007b), and a search command; decisions in [ADR-0009](adr/0009-search-index.md) | Azure free trial, or the M6 shutoff | Done (2026-12-25) |
| M5b | Company careers and values pages, with the guardrails in ADR-0001h; planned separately | M5 | Not started |
| M6 | Automatic spending shutoff, working before the subscription becomes pay-as-you-go ([ADR-0010](adr/0010-spending-shutoff.md)); then LangChain RAG generation with citations, job description generator first ([ADR-0011](adr/0011-grounded-generation.md)) | Pay-as-you-go subscription and Azure OpenAI quota; a chat model choice | Done (2026-12-26) |
| M7 | Azure Functions wrapper on Flex Consumption (timer + HTTP triggers: generate, and retrieve-only per ADR-0005e) | Azure OpenAI quota | Not started |
| M8 | CI/CD deploy pipeline + nightly live tests | Azure OpenAI quota | Not started |
| M9 | Extend to rubric and interview-prep generators; SpectrumHire integration through the retrieve endpoint (its Interview Plan Builder's grounding slot); BDD capstone; README polish | Azure OpenAI quota | Not started |

Since M3 there's a demoable local CLI, `uv run freshrubric ingest`, that fetches real postings and writes normalized JSON, with no cloud dependency.

## Drift-detection agent swarm (ADR-0002)

| Milestone | What | Needs | Status |
|---|---|---|---|
| M10 | Drift Finding schema + snapshot diffing; one agent per current source | M5 | Not started |
| M11 | Review queue + decision log (every approve/reject/edit recorded by category) | M10 | Not started |
| M12 | Approved findings reach the generators (mechanism decided in planning) | M11 + planning decision | Not started |
| M13 *(future)* | New agents for additional sources, each after its own access/ToS/rate-limit review | M10–M12 proven | Not started |
| M14 *(future)* | Trust-report tooling + judgment-learning mechanism | M11 + real track record | Not started |
