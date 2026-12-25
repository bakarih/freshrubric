---
paths:
  - "tests/**"
---

# Writing tests

- **Test first.** Write the failing test, watch it fail for the right reason, then write the code (ADR-0001e).
- **The unit suite never touches the network or Azure.** Use mocks, fixtures, Azurite, and in-memory fakes behind thin interfaces. Fake HTTP by passing an `httpx.MockTransport` to `build_client`. It gates every PR.
- **Storage tests run against Azurite** through the `azurite` fixture, which starts it when it isn't running. That needs Node (ADR-0007e).
- **Live tests are split by cost.** The three real job board fetches run on every PR, in the `live-fetch` job (ADR-0006d). Mark such a test `live`: the default run leaves it out, and `uv run pytest -m live --no-cov` runs it. It fails on a changed response and skips when a board is down. Anything touching real Azure resources (Blob, AI Search, Azure OpenAI) runs nightly only, because it costs money and needs secrets.
- **BDD stays thin.** pytest-bdd is capped at 3–4 feature files. A 5th is a signal it belongs in plain pytest.
- **Coverage is gated at 100% line and branch for `src/`** (ADR-0005c). CI runs `pytest --cov` and fails below 100%. Cover a branch with a test; use `# pragma: no cover` only for genuinely unreachable or defensive code, with the reason on the same line.
- **Fixtures keep real structure, never real text** (ADR-0005d). Invent every company name, title, description, URL and id.
- **Test directories are packages.** Each has an empty `__init__.py`, so two boards can each have a `test_normalize.py` without mypy seeing a duplicate module. Add one when you add a test directory.
- **Tests are typed too** (`-> None`, typed fixtures); `assert` is allowed here (ADR-0003c).
- Run `uv run pytest --cov`.
