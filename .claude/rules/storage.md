---
paths:
  - "src/freshrubric/storage/**"
  - "src/freshrubric/pipeline.py"
  - "tests/storage/**"
  - "tests/test_pipeline.py"
---

# Working on storage or the pipeline

- **All reads and writes go through `Store`** (ADR-0007d). Every version of it passes the same tests in `tests/storage/test_store.py`. Add new behavior there first.
- **Rewrite a posting only when it's new, changed, closed or reopened** (ADR-0007a). An unneeded write makes the search indexer embed that posting again, which costs money.
- **Write the state file last.** The next run relies on that to finish an interrupted one.
- **Close a posting only on good evidence, and never delete one** (ADR-0007b). A failed fetch, an unreadable posting or a suddenly empty board closes nothing. The one exception is a company marked `left_out`: it's closed first and deleted a day later, because the indexer doesn't notice a deleted blob (ADR-0007h).
- **Always set `closed` to `true` or `false` on a posting's metadata.** The indexer needs an explicit `false` to bring a reopened job back.
- **A missing file and a broken store are different things.** Return `None` only when the file really isn't there; raise `StorageError` for everything else.
- **Never put a connection string in an error message, a log or a command-line flag.** It holds a key.
- **Azurite's version is set in two places:** `tests/azurite/package.json` and `.github/workflows/ci.yml`. A test fails if they differ.
- **Real Azure is reached with a sign-in, never a key** (ADR-0008c): `BlobStore.sign_in`. `BlobStore.connect` takes a connection string and is for Azurite.
