---
paths:
  - "pyproject.toml"
  - "uv.lock"
  - "tests/azurite/**"
  - ".github/dependabot.yml"
---

# Changing dependencies or project config

- **A new runtime dependency is a planning decision**, and a load-bearing one also needs an ADR (AGENTS.md). Don't add one inline.
- **Use `uv add` / `uv add --dev`.** Never hand-edit `uv.lock`; CI runs `uv sync --locked` and fails on a stale lock.
- **Dev tools go in the `dev` dependency group** (ADR-0003e).
- **New releases wait 7 days** (ADR-0003e): `exclude-newer` for uv, `min-release-age` for npm, `cooldown` for Dependabot. Don't shorten it. For an urgent security fix, exempt that one package with `exclude-newer-package`, and remove the exemption once the release is 7 days old.
- **Never run a package that isn't in a lockfile,** such as through `npx` or `uvx`. Azurite is locked in `tests/azurite/` and installed with `npm ci --ignore-scripts`.
- **The Python pin (`==3.13.*`) follows the Functions runtime** (ADR-0004). Changing it is a deliberate, planned version bump.
- Lint, type-check and test settings here implement ADR-0003c; changing the rule set is a planning decision.
