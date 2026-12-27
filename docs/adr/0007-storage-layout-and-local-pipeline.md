# ADR-0007: Storage layout, closed jobs, and the local pipeline

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Bakari Holmes
- **Builds on:** [ADR-0001b](0001-reality-grounding-layer.md#adr-0001b-storage-and-indexing-blob-storage--azure-ai-search-indexer) (raw and normalized JSON in Blob Storage, read by an Azure AI Search indexer).

## Context

M2 fetches and normalizes one company's board. M3 runs that over the whole seed list and saves the result, to a local folder or to Blob Storage. What it writes is what the Azure AI Search indexer reads at M5, so the layout has to suit the indexer from the start.

What Microsoft's docs say about that indexer, read on 2026-12-25:

- It decides what to reprocess from a blob's `LastModified` time. Saving a blob again, even unchanged, should therefore make it embed that posting again, at a cost. The docs say this about metadata; for identical content it's an inference.
- It ignores deleted blobs by default. It can remove a document when a chosen metadata value marks its blob as deleted, but the rule has to be in place from the indexer's first run.
- In its `json` mode, one blob is one search document. The modes that read many documents from one blob don't support deletion detection.

One run over the first six boards is about 22 MB of JSON, or 2.8 MB compressed.

## Decision

### ADR-0007a: One file per posting, written only when it changes

| Path | Contents | Written |
|---|---|---|
| `raw/{board}/{token}/{UTC time}.json.gz` | The board's response, compressed | Every run |
| `postings/{board}/{token}/{source id}.json` | One normalized posting, plus `closed_at` | When it's new, changed, closed or reopened |
| `state/{board}/{token}.json` | Each posting's content fingerprint and closed date, and when the board was last fetched | Every successful run, last |

- **The fingerprint covers everything except `retrieved_at`.** An unchanged posting isn't rewritten, so `retrieved_at` in a file means "when this version was fetched". The state file says when the board was last checked.
- **State is written last.** If a run is interrupted, the next one repeats the unfinished work and ends in the same place.
- **Source ids are percent-encoded in file names.** They come from outside and could contain a `/`.
- **The raw response is saved before it's normalized,** so it's kept even when normalizing fails. It's the decoded JSON written back out, not the exact bytes the board sent.

### ADR-0007b: Closed jobs are marked, not deleted

A saved posting that's missing from a successful fetch gets `closed_at` in its JSON and `closed=true` in its blob metadata. If the job comes back, both are cleared. Deleting was the alternative. It would lose the history that drift detection (ADR-0002) needs.

A posting is never closed on weak evidence:

- **A failed fetch or an unreadable response** changes no postings for that board.
- **A posting that fails validation** is still on the board, so it isn't closed. If its id can't be read either, nothing on that board is closed in that run.
- **A board that had open postings and now returns none** counts as failed, and nothing is closed. If a company really does close its last job, that's handled by hand.

**A posting left out on purpose is closed.** An Ashby job that becomes unlisted must stop being cited, so a skip records whether it was deliberate.

### ADR-0007c: Every raw response is kept

Each run adds one compressed file per company. Daily runs would add about 1 GB a year, which costs pennies. Past data can then be normalized again after a bug, and drift detection has a real before and after. The raw files stay in private storage and are never committed (ADR-0005d).

### ADR-0007d: `azure-storage-blob`, behind a small interface

The pipeline writes through a small `Store` interface with two versions: a local folder and Blob Storage. The Blob version uses **`azure-storage-blob`**, Microsoft's library and freshrubric's third runtime dependency. Calling the REST API with httpx was the alternative, but that means hand-writing Azure's request signing.

### ADR-0007e: Azurite in the normal test run

Storage tests run against both versions of `Store`. The Blob ones use **Azurite**, Microsoft's local emulator, on its standard port:

- **In CI,** a service container next to the `check` job (ADR-0003f).
- **Locally,** the test run uses an Azurite that's already running, or starts a pinned version through `npx` and stops it afterwards. That needs Node, and a network connection the first time.

No Azure account or secret is involved.

### ADR-0007f: The command

`freshrubric ingest` runs the pipeline and saves to `data/`, which git ignores. `--out` picks another folder, `--only` limits the companies, and `--blob` saves to Blob Storage instead. The connection string is read only from the `AZURE_STORAGE_CONNECTION_STRING` environment variable, because a flag would leave it in shell history. The command exits with an error if any board failed. It uses the standard library's `argparse`.

### ADR-0007g: At most 250 postings from one company

*Added 2026-12-26, with the longer company list ([ADR-0006c](0006-http-client-and-live-fetch.md#adr-0006c-the-seed-list)).*

The free search tier holds about 5,000 postings at today's size, and three of the new companies post more than 600 jobs each. So a run keeps 250 postings from each board: the newest, taking turns between departments so that one large team doesn't crowd out the rest.

- **A posting over the limit is left out on purpose,** so it leaves search the way an unlisted one does (ADR-0007b). Its `closed_at` then means "no longer kept", not always "taken down". The raw response still holds it.
- **On the day it was added, 18 companies kept 3,455 of their 5,760 postings.** All 18 at the limit would be 4,500, which still fits. Past about 20 at the limit, the limit has to drop, or the search tier has to change.

### ADR-0007h: Leaving a company out

*Added 2026-12-27.*

A company may ask not to be included, or its job board's terms may change. Taking it out should be quick and leave nothing behind. So a company has a `left_out` line in `seeds.toml`, and this is **the one exception to "marked, not deleted"** (ADR-0007b).

- **First run: out of search.** A left-out company isn't fetched. Every posting saved for it is marked closed, so the next index run drops them all.
- **A run at least 23 hours later: its files are deleted.** That covers the postings and the raw responses. They can't go at once, because the indexer doesn't notice a deleted blob, and the posting would stay in search for good. 23 hours leaves room for a nightly index run in between.
- **The entry stays in the list.** It's the record that the company was left out on purpose, and without it nothing would clean up.
- **The state file goes first.** A company that's put back, at any point, is saved again as if it were new.
- **`Store` can now list a folder and delete a file.** Nothing else uses either one.

Azure's soft delete keeps the deleted files for 7 more days ([ADR-0008](0008-azure-foundation.md)). Deleting by hand in the Azure portal was the alternative. It's easy to get in the wrong order, and the next run would fetch the company again.

## Consequences

- The indexer only sees postings that really changed, which keeps embedding costs down.
- **M5 has to set the closed-job rule before the indexer's first run.** Added later, it misses anything already closed.
- One bad board doesn't stop the others, but the run still ends with an error so it gets noticed.
- State is a second record of what's stored. If it's lost, the next run rewrites every open posting, and jobs that closed in the meantime have to be found from the raw files.
- Running the tests locally now needs Node as well as uv.
- How the deployed app signs in to Blob Storage without a stored key is decided at M4.

## Later notes

- **2026-12-25, while building M3:**
  - The `closed` metadata is always present, as `true` or `false`. Azure's indexer needs an explicit "not deleted" value to bring a reopened job back, so clearing it isn't enough (ADR-0007b).
  - A board where every posting is unreadable counts as failed, even on a first run. Otherwise it would look like a success that saved nothing (ADR-0007b).
- **2026-12-25:** local tests no longer start Azurite through `npx`, which pinned Azurite but not the packages it installs. It now runs from a lockfile in `tests/azurite/` (ADR-0007e).
