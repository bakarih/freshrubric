# ADR-0005: Posting model, test policy, and the retrieve-only endpoint

- **Status:** Accepted
- **Date:** 2026-12-11
- **Deciders:** Bakari Holmes
- **Resolves:** the coverage policy that [ADR-0003f](0003-python-toolchain-and-conventions.md#adr-0003f-ci-shape) left to M1.
- **Amended by:** [ADR-0012](0012-hosted-retrieval.md). Only the retrieve operation of ADR-0005e is hosted. Generation stays a command.

## Context

M1 is the first application code: one common `JobPosting` model, and one normalizer per job board that turns the board's raw JSON into postings. That needs a validation and serialization library (freshrubric's first runtime dependency), an id scheme that holds up across three boards, a coverage policy, and a rule for what goes into test fixtures in a public repo.

The three boards' real responses were sampled on 2026-12-10 and disagree in ways the model has to absorb:

- **Greenhouse** HTML-escapes the description twice, gives timestamps with a US-Eastern offset, and has no workplace or employment type.
- **Lever** has no company name in the payload, gives `createdAt` in epoch milliseconds, and leaves `salaryRange` out entirely on some boards.
- **Ashby** has no company name either, and its `isRemote` flag is true on hybrid jobs.

SpectrumHire's Interview Plan Builder (its `docs/SPEC_INTERVIEW_BUILDER.md`) also has a slot for freshrubric: a `GroundingProvider` that retrieves real postings with ids, which SpectrumHire then cites from its own prompts.

## Decision

### ADR-0005a: Pydantic v2 for wire models and the domain model

**Pydantic v2** is the first runtime dependency. Each board gets wire models of its raw payload, which validate the untrusted JSON at the boundary. Those are mapped into one frozen `JobPosting` model, which serializes to the JSON that later lands in Blob Storage (M3/M5). Stdlib dataclasses were the alternative: no dependency, but validation and (de)serialization would be hand-written. LangChain (M6) depends on Pydantic anyway, and the mypy Pydantic plugin keeps `--strict` (ADR-0003b) honest.

### ADR-0005b: Namespaced posting ids

A posting's id is `{board}:{board_token}:{source_id}`, for example `greenhouse:acme:8332467`. It's stable across runs, unique across boards (Greenhouse ids are integers, and Lever and Ashby ids are UUIDs), and readable in logs. It's also the citation id: anything that cites a posting cites it by this id.

### ADR-0005c: Coverage policy

**100% line and branch coverage of `src/`**, enforced in CI with pytest-cov (`fail_under = 100`, `branch = true`). The one escape hatch is `# pragma: no cover` with the reason on the same line, for genuinely unreachable or defensive code. Normalizers are pure functions over fixtures, so full coverage is cheap to hold from the first line and gets harder to add later.

### ADR-0005d: Fixture policy: real structure, synthetic text

Fixtures are built from responses recorded from the real APIs, keeping their keys, types, nesting, and quirks (escaped HTML, epoch timestamps, missing keys, empty compensation). Every company name, title, description, URL, and id is replaced with invented values. No third-party posting text is committed to this MIT-licensed public repo. The recordings themselves are never committed.

### ADR-0005e: A retrieve-only endpoint alongside the generate endpoint

At M7, the HTTP trigger serves two operations:

- **generate:** grounded generation with citations, as ADR-0001 describes
- **retrieve:** a query in, the most relevant postings out, each with its ADR-0005b id, title, company, URL, board, posting date, and a short excerpt. No generation.

Retrieve lets a caller ground its own prompts. SpectrumHire keeps its own Claude prompts and uses this to fill its `GroundingProvider` slot (integration at M9). This decision covers the interface only, not how any caller builds its prompts.

## Consequences

- One runtime dependency from M1 on. The domain model and the wire models validate the same way, and the stored JSON is whatever `JobPosting` serializes to.
- `JobPosting` carries every field a citation needs from the start, so M7's retrieve endpoint and SpectrumHire's citations need no later schema change.
- One malformed posting must not empty a whole board, so normalizers skip and report a bad posting instead of failing the batch.
- The coverage gate fails a PR that adds untested code. The pragma escape hatch is visible in review because it has to carry a reason.
- Fixtures test structure, not real-world wording. A separate check over fresh real responses (not committed) catches shapes the fixtures don't cover. From M2, the live fetch job does that on every PR (ADR-0003f).
- The retrieve endpoint is a second public operation on the Function App, so it shares the function-level auth key that ADR-0001g puts on the HTTP endpoint.

## Later notes

- **2026-12-25:** three calls made while building the Ashby normalizer were confirmed. Jobs a board marks as unlisted are skipped. Pay is dropped when the board says not to display it on the posting. Equity given as a percentage is recorded as equity with no amounts, because the amount fields hold money.
- **2026-12-25:** Greenhouse postings now carry pay where the board publishes it ([ADR-0006f](0006-http-client-and-live-fetch.md#adr-0006f-greenhouse-pay-comes-from-the-listing)).
