---
paths:
  - "src/freshrubric/search/**"
  - "tests/search/**"
---

# Working on search

- **What the index holds is decided in ADR-0009.** Changing the embedding model or the vector size means rebuilding the index and embedding every posting again.
- **The closed-job rule goes in before the indexer** (ADR-0007b, ADR-0009c). Azure starts an indexer as soon as it's created, so `set_up` creates it last.
- **Two keys pass through this code** (ADR-0009e). Never print, log or save one, and never put one, or a reply that holds one, in an error message.
- **Real Azure is reached with a sign-in, never a key** (ADR-0008c): `clients.sign_in`.
- **Tests use `tests/search/fakes.py`.** Azure AI Search has no local emulator (ADR-0009f). When real Azure behaves in a way the fake doesn't, teach the fake first.
- **The free tier wants 180 seconds between runs.** `index.run` waits its turn, so don't add a loop that runs the indexer often.
