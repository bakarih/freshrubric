# ADR-0006: HTTP client layer, seed list, and the live fetch check

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Resolves:** the live fetch job's retry and flakiness policy that [ADR-0003f](0003-python-toolchain-and-conventions.md#adr-0003f-ci-shape) left to M2.

## Context

M1 put the `JobPosting` model and the three normalizers in the repo, tested offline. M2 is the code that calls the real job boards. That needs an HTTP library (freshrubric's second runtime dependency), a retry policy, a list of which companies to fetch, and a rule for what the live check on every PR ([ADR-0001e](0001-reality-grounding-layer.md#adr-0001e-infrastructure-as-code-cicd-and-testing)) does when it fails.

What the three APIs' docs say, read on 2026-12-25:

- **None needs a key** to read a board's published jobs.
- **Only Lever pages its listing** (`skip` and `limit`). Greenhouse and Ashby return every job in one response.
- **No rate limit is published** for reading. Greenhouse says only that requests "may be rate limited for security and traffic reasons".

Real calls on the same day showed one thing the docs don't: Greenhouse documents `pay_transparency=true` only on its single-job endpoint, but the listing endpoint accepts it too and returns `pay_input_ranges` on every job. Not every company fills it in. One board had pay on about four jobs in five, another on about two in five, and a third on none.

## Decision

### ADR-0006a: httpx, used synchronously

**httpx** is the HTTP library. It's fully typed, so it holds up under `mypy --strict` (ADR-0003b), and its `MockTransport` fakes responses in tests without a separate mocking library. It also has an async client if the Functions work at M7 wants one. requests (needs separate type stubs and a mocking library, no async) and the standard library's `urllib` (no dependency, but more hand-written code) were the alternatives.

Calls are synchronous, one request at a time. A run is six boards today, so parallel fetching would add complexity and load on the boards for no real gain.

### ADR-0006b: A hand-written retry policy

One shared function makes every GET, with up to **4 attempts**:

- **Retried:** timeouts and connection errors, 429, and 500, 502, 503 and 504.
- **Waits:** 1 s, then 2 s, then 4 s. If the board sends a `Retry-After` in seconds, that's used instead, capped at 30 s.
- **Not retried:** any other 4xx, a redirect, or a body that isn't JSON.

The loop is about 30 lines and fully unit-tested, so no retry library is added. Failures surface as three errors: the board is unavailable (retries ran out), the board isn't found (404, so the seed's token is wrong or gone), or the board's response is wrong (everything else).

### ADR-0006c: The seed list

The companies freshrubric fetches live in one checked-in file, `src/freshrubric/seeds.toml`: one entry per company with its board, board token and display name. Lever and Ashby payloads carry no company name, so the display name comes from here.

The first list is six boards that normalized with no skipped postings in M1's real-data check: three on Greenhouse, one on Lever and two on Ashby. It's a starting set to prove the fetchers, not a product decision about coverage. Tokens are checked when the file loads (letters, digits, `.`, `_` and `-` only) because they go into a URL.

**Only boards in the seed list are fetched.** There's no general-purpose crawling, the same rule ADR-0001h sets for careers pages.

### ADR-0006d: The live check blocks on a shape change, not on an outage

A second CI job, `live-fetch`, runs on every PR and every push to `main`. It fetches one board per provider through the real client and normalizer. It's a required check.

- **A board that's unavailable after retries** (down, rate limiting, timing out) makes that board's test skip with a visible warning. The job still passes. A third party's outage can't hold up a merge.
- **A changed response fails the job** and blocks merging until the normalizer is fixed: the top level no longer parses, the board's token is gone, nothing normalizes, more than 5% of postings are skipped, an id repeats, or a timestamp isn't UTC.

The default `pytest` run excludes the live tests, so the unit suite still needs no network (ADR-0001e).

### ADR-0006e: An identifying User-Agent

Every request sends a `User-Agent` that names freshrubric and links to this repo, so a board's operator can see who is calling and why. ADR-0001h already requires this for careers pages. It applies to the job board APIs too.

### ADR-0006f: Greenhouse pay comes from the listing

The Greenhouse client asks for `pay_transparency=true` on the listing, and the normalizer maps each `pay_input_ranges` entry to a `CompensationRange`: the amounts (given in cents), the currency, and the range's title as its summary.

- **No pay period is stored.** Greenhouse doesn't say whether a range is yearly or hourly, and the rule is to leave a field empty rather than guess.
- **The parameter is undocumented on the listing**, so the live check also fails if Greenhouse jobs stop carrying the `pay_input_ranges` key. The fallback then is the documented single-job call, at one request per job. That costs over a thousand requests per run on the first seed list, so switching to it is a decision for planning, not an automatic fallback.
- Pay that a company writes only into its description text isn't extracted.

## Consequences

- Two runtime dependencies. HTTP is faked in unit tests with the library's own transport, so the test suite gains no mocking dependency.
- Every board call goes through one function, so the retry policy, timeouts and User-Agent can't drift between boards.
- A wrong or retired board token fails loudly (not found) instead of looking like an empty board.
- The live check is a required check that depends on third parties. The skip-on-outage rule keeps that from blocking merges, at the cost that an outage hides a shape change until the board is back.
- If a board refuses GitHub's runners outright, the live job fails on every PR. That's handled in planning if it happens, not by loosening the check silently.
- Greenhouse pay costs no extra requests while the listing keeps returning it.
- Fetching every seed in one run, writing the results and the CLI are M3.

## Later notes

- **2026-12-26:** the maintainer chose 12 more companies, for frontier AI labs, large tech companies, and sales, support and finance roles: OpenAI, Anthropic, Mistral, Cohere, Perplexity, Scale AI, Databricks, DoorDash, Coinbase, Reddit, Notion and Ramp (ADR-0006c). Each board was read once in CI before it was added. A run is now 18 boards, one request at a time.
