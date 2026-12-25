---
paths:
  - "src/freshrubric/sources/**"
  - "tests/sources/**"
  - "tests/fixtures/**"
---

# Working on a job board source

- **One subpackage per board** under `src/freshrubric/sources/<board>/`: `client.py` fetches the raw payload, `wire.py` models it, `normalize.py` maps it to `JobPosting`. The package exports `fetch` and `normalize`, and `sources/fetch.py` joins them (ADR-0005, ADR-0006).
- **Every request goes through `sources/http.py`** (`build_client`, `get_json`), so retries, timeouts and the User-Agent stay the same everywhere (ADR-0006b/e). Requests go one at a time.
- **Only fetch companies in `seeds.toml`** (ADR-0006c). Adding a company or a job board is a planning decision.
- **Validate raw input with wire models** that subclass `sources.common.WireModel` (unknown keys ignored). Validate each posting separately, through `normalize_each`, so one bad posting is skipped and reported, never fatal. A malformed top level still raises.
- **Ids are namespaced:** build them with `posting_id(board, board_token, source_id)` (ADR-0005b). They are citation ids, so they must stay stable.
- **Timestamps must carry a timezone.** Convert epoch values explicitly to UTC; `JobPosting` converts the rest. Never assume a naive time's zone.
- **Leave a field empty rather than guess.** If a board doesn't publish workplace type, pay or an "About" section, leave it `None` or empty instead of inferring it from free text.
- **Fixtures keep the real structure with synthetic text** (ADR-0005d). Record a real response, keep its keys, types and quirks, and invent every name, title, description, URL and id. List the quirks a fixture keeps in `tests/fixtures/README.md`.
- **Check new mapping code against fresh real responses** before opening the PR (not committed), as well as against the fixtures.
