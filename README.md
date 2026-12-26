# freshrubric

A grounding layer that keeps AI-generated hiring content tied to the real, current job market.

[SpectrumHire](https://interviewrubric.com) generates interview rubrics, job descriptions, and interview-prep plans. Today those generators work from a model's training data plus whatever the user pastes in. Training data goes stale: hiring language changes, companies rewrite their values pages, and interview loops for the same title look different from company to company.

freshrubric fixes that. It ingests live job postings and company culture context, indexes them for retrieval, and grounds generation in what real companies are posting right now, with **citations back to the real postings** so every grounded claim can be checked.

## Status

**freshrubric can fetch real job postings, search them by words and by meaning, and write a job description that cites them. It only runs when someone runs a command: there's no schedule and no hosted service yet.**

- **Built (Milestone 1):** one common `JobPosting` model, and normalizers that turn Greenhouse, Lever and Ashby job board responses into it.
- **Built (Milestone 2):** clients that fetch from those three job boards, with retries and a clear User-Agent, for a short [list of companies](src/freshrubric/seeds.toml).
- **Built (Milestone 3):** a command that fetches every company in the list and saves the raw and normalized postings, to a local folder or to Azure Blob Storage. It rewrites only what changed, and marks jobs that were taken down.
- **Built (Milestone 4):** the [Azure setup](infra/README.md), described in Bicep and deployed to one account: storage, AI Search, logs and a monthly budget. The command signs in to storage without a stored key.
- **Built (Milestone 5):** a search index over the saved postings, in Azure AI Search. `freshrubric index run` adds what's new and drops jobs that were taken down, and `freshrubric search "backend engineer"` prints the best matching open jobs with links. Both need your own Azure setup.
- **Built (Milestone 6):** `freshrubric generate job-description "backend engineer"` writes a job description from up to 8 open jobs. Every responsibility and requirement links to a posting and quotes it, and code checks that the quote is really there. That proves the quote is real, not that it supports the line, so read it before you use it. An automatic shutoff pauses the AI models when they pass a daily limit.
- **Tested:** offline against fixtures, with 100% line and branch coverage enforced in CI. Blob Storage is tested against Azurite, Microsoft's local emulator, and search against a fake, because it has no emulator. A run against real Azure on 2026-12-25 saved 1,567 postings that matched a local run, apart from the time each was fetched, and all of them were then indexed. A second CI job fetches one real board per provider on every PR and fails if a board's response has changed. Generation is tested with a fake model in CI, and measured with the real one by hand.
- **Not built yet:** the schedule, company culture context, and rubrics and interview-prep plans. In "How it will work" below, every step works for job postings when run by hand, with job descriptions as the only output so far.
- **Decided:** architecture and scope ([ADR-0001](docs/adr/0001-reality-grounding-layer.md), [ADR-0002](docs/adr/0002-drift-detection-agent-swarm.md)), toolchain and CI ([ADR-0003](docs/adr/0003-python-toolchain-and-conventions.md)), hosting ([ADR-0004](docs/adr/0004-flex-consumption-hosting.md)), the posting model and test policy ([ADR-0005](docs/adr/0005-posting-model-and-test-policy.md)), fetching ([ADR-0006](docs/adr/0006-http-client-and-live-fetch.md)), storage ([ADR-0007](docs/adr/0007-storage-layout-and-local-pipeline.md)), the Azure setup ([ADR-0008](docs/adr/0008-azure-foundation.md)), the search index ([ADR-0009](docs/adr/0009-search-index.md)), the spending shutoff ([ADR-0010](docs/adr/0010-spending-shutoff.md)), and generation ([ADR-0011](docs/adr/0011-grounded-generation.md)).
- See the [roadmap](docs/roadmap.md) for what's next. This README is updated as each milestone lands. If it says something is built, it is in this repo.

## Try it

You need [uv](https://docs.astral.sh/uv/). No account or API key.

```bash
git clone https://github.com/bakarih/freshrubric.git
cd freshrubric
uv run freshrubric ingest
```

This fetches about 1,500 real postings from six companies and saves them to `data/`, one JSON file each under `data/postings/`. Run it again later to see what's new, changed or closed. `uv run freshrubric ingest --help` lists the options.

## How it will work

1. **Ingest.** A scheduled job pulls postings from the public, no-auth job board APIs of Greenhouse, Lever, and Ashby. No scraping.
2. **Normalize.** Each source maps into one common `JobPosting` schema, so adding a new board only touches the ingestion layer.
3. **Store.** Raw and normalized JSON, plus company culture/values context, land in Azure Blob Storage.
4. **Index.** An Azure AI Search indexer builds a hybrid (keyword + vector) index.
5. **Retrieve and generate.** On request, the most relevant postings and culture context are retrieved and a LangChain chain grounds an Azure OpenAI completion in them.
6. **Cite.** The output links back to the real postings it was grounded in.

A second flow ([ADR-0002](docs/adr/0002-drift-detection-agent-swarm.md)) adds a drift-detection agent swarm that watches the index over time and proposes generator updates for human review.

Full detail, with diagrams: [docs/architecture.md](docs/architecture.md).

## Planned stack

Python · Azure Functions · Azure Blob Storage · Azure AI Search · Azure OpenAI · LangChain (LangGraph only if a real multi-step need appears) · Bicep · GitHub Actions · Application Insights · pytest / pytest-bdd

## Design principles

- **Sanctioned data only.** Public job board APIs and companies' own careers pages, fetched with robots.txt checks, rate limits, and a clear User-Agent.
- **Grounded means verifiable.** Output carries citations to its sources.
- **A real cost ceiling, not just an alert.** Low per-minute limits on every AI model, plus an automatic shutoff that pauses them at a daily limit or when the monthly budget is reached. It isn't instant: in a live test, the chat model took about 23 minutes to stop completely.
- **Humans approve changes.** Drift findings start at 100% human review, with autonomy granted only against measured results.
- **Plan first, then build.** Decisions are made in planning and recorded as ADRs; AI-assisted coding implements decided designs. See [AGENTS.md](AGENTS.md).

## Docs

- [Architecture walkthrough](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Architecture Decision Records](docs/adr/README.md)
- [Agent rules: where each AI instruction lives and when it loads](docs/agent-rules.md)

## License

[MIT](LICENSE) © 2026 Bakari Holmes
