"""Fetch every seed's board and save what changed (ADR-0007)."""

import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from freshrubric.postings import (
    JobPosting,
    NormalizeResult,
    SkippedPosting,
    UtcDatetime,
)
from freshrubric.seeds import Seed
from freshrubric.sources.common import describe
from freshrubric.sources.fetch import fetch_payload, normalize_payload
from freshrubric.sources.http import FetchError
from freshrubric.storage import StorageError, Store

# The free search tier holds about 5,000 postings in all (ADR-0007g).
MOST_PER_BOARD: Final = 250
_LONG_AGO: Final = datetime.min.replace(tzinfo=UTC)
# The blob metadata the search indexer uses to drop closed jobs (ADR-0007b).
_OPEN: Final = {"closed": "false"}
_CLOSED: Final = {"closed": "true"}
# Long enough for the nightly index run to drop a left-out company's postings before
# they're deleted, and short enough that a nightly fetch isn't a minute too early.
_TIME_TO_LEAVE_SEARCH: Final = timedelta(hours=23)


@dataclass(frozen=True, kw_only=True)
class BoardReport:
    """What one run did for one board.

    Attributes:
        seed: The company.
        new: Postings saved for the first time.
        changed: Postings saved again because their content changed.
        unchanged: Postings left as they were.
        closed: Postings marked closed.
        reopened: Closed postings that came back.
        skipped: Postings the normalizer left out, or over the board's limit.
        deleted: Files deleted because the company is left out.
        error: Why the board failed, or ``None``. A failed board changes no
            postings.
    """

    seed: Seed
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    closed: int = 0
    reopened: int = 0
    skipped: int = 0
    deleted: int = 0
    error: str | None = None

    @property
    def failed(self) -> bool:
        """Whether the board failed."""
        return self.error is not None


class _PostingState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fingerprint: str
    closed_at: UtcDatetime | None = None


class _BoardState(BaseModel):
    """What's already saved for one board, by the board's own posting ids."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    last_fetched_at: UtcDatetime | None = None
    postings: dict[str, _PostingState] = {}

    def open_ids(self) -> set[str]:
        return {key for key, saved in self.postings.items() if saved.closed_at is None}


def run(
    seeds: Iterable[Seed],
    client: httpx.Client,
    store: Store,
    *,
    now: Callable[[], datetime],
    most: int = MOST_PER_BOARD,
) -> tuple[BoardReport, ...]:
    """Fetch each seed's board in turn and save what changed.

    A board that fails is reported and the rest still run. A company that's left out
    isn't fetched: its postings are closed, and a later run deletes its files.

    Args:
        seeds: The companies to fetch.
        client: The client from ``build_client``.
        store: Where to save.
        now: Gives the current time, with a timezone.
        most: The most postings to keep for each board.

    Returns:
        One report per seed, in order.

    Raises:
        StorageError: If the store can't be read or written. This stops the run,
            and the next run picks up where it left off.
    """
    return tuple(
        _leave_out(seed, store, now().astimezone(UTC))
        if seed.left_out
        else _run_board(seed, client, store, now().astimezone(UTC), most)
        for seed in seeds
    )


def _leave_out(seed: Seed, store: Store, when: datetime) -> BoardReport:
    """Close all of a company's postings, then delete its files a day later.

    The search indexer drops a posting that's marked closed, but it doesn't notice one
    that's deleted, which would stay in search for good (ADR-0007h).
    """
    # Deleted first, so a company that's put back is saved again as if it were new.
    store.delete(_state_path(seed))
    postings = store.list_files(_postings_folder(seed))
    closed = 0
    last_closed = _LONG_AGO
    # Goes by the files, since an interrupted run may have saved some that the state
    # file never listed.
    for path in postings:
        document = _read_posting(store, path)
        if document["closed_at"] is None:
            _close(store, path, document, when)
            closed += 1
        else:
            closed_at = datetime.fromisoformat(document["closed_at"])
            last_closed = max(last_closed, closed_at)
    if closed or when - last_closed < _TIME_TO_LEAVE_SEARCH:
        return BoardReport(seed=seed, closed=closed)
    files = postings + store.list_files(_raw_folder(seed))
    for path in files:
        store.delete(path)
    return BoardReport(seed=seed, deleted=len(files))


def _run_board(
    seed: Seed, client: httpx.Client, store: Store, when: datetime, most: int
) -> BoardReport:
    try:
        payload = fetch_payload(seed, client)
    except FetchError as error:
        return BoardReport(seed=seed, error=str(error))
    # Saved before normalizing, so it's kept even if that fails.
    store.write(_raw_path(seed, when), gzip.compress(json.dumps(payload).encode()))
    try:
        result = normalize_payload(seed, payload, retrieved_at=when)
    except ValidationError as error:
        return BoardReport(seed=seed, error=f"unreadable response: {describe(error)}")
    state = _read_state(store, seed)
    unreadable = [skip for skip in result.skipped if not skip.deliberate]
    if not result.postings and (unreadable or state.open_ids()):
        problem = f": {unreadable[0].reason}" if unreadable else ""
        return BoardReport(seed=seed, error=f"no readable postings{problem}")
    return _save(store, seed, state, _within_limit(result, most), when)


def _within_limit(result: NormalizeResult, most: int) -> NormalizeResult:
    """Keep a large board's newest postings, taking turns between departments.

    The rest are left out on purpose, so they leave search like closed ones.
    """
    newest_first = sorted(
        result.postings,
        key=lambda posting: (posting.posted_at or _LONG_AGO, posting.source_id),
        reverse=True,
    )
    departments: Counter[str | None] = Counter()
    turns: list[tuple[int, str]] = []
    for posting in newest_first:
        turns.append((departments[posting.department], posting.source_id))
        departments[posting.department] += 1
    turns.sort(key=lambda turn: turn[0])
    kept = {source_id for _, source_id in turns[:most]}
    over = tuple(
        SkippedPosting(
            source_id=posting.source_id,
            reason=f"over the limit of {most} postings",
            deliberate=True,
        )
        for posting in result.postings
        if posting.source_id not in kept
    )
    return NormalizeResult(
        postings=tuple(p for p in result.postings if p.source_id in kept),
        skipped=result.skipped + over,
    )


def _save(
    store: Store,
    seed: Seed,
    state: _BoardState,
    result: NormalizeResult,
    when: datetime,
) -> BoardReport:
    """Write what's new, changed, reopened or closed, then the state, last."""
    saved = dict(state.postings)
    counts: Counter[str] = Counter()
    for posting in result.postings:
        fingerprint = _fingerprint(posting)
        outcome = _compare(saved.get(posting.source_id), fingerprint)
        counts[outcome] += 1
        if outcome == "unchanged":
            continue
        document = posting.model_dump(mode="json") | {"closed_at": None}
        path = _posting_path(seed, posting.source_id)
        store.write(path, _encode(document), metadata=_OPEN)
        saved[posting.source_id] = _PostingState(fingerprint=fingerprint)

    gone = _gone(state, result)
    for source_id in gone:
        path = _posting_path(seed, source_id)
        _close(store, path, _read_posting(store, path), when)
        saved[source_id] = _PostingState(
            fingerprint=saved[source_id].fingerprint, closed_at=when
        )

    new_state = _BoardState(last_fetched_at=when, postings=saved)
    store.write(_state_path(seed), _encode(new_state.model_dump(mode="json")))
    return BoardReport(
        seed=seed,
        new=counts["new"],
        changed=counts["changed"],
        unchanged=counts["unchanged"],
        closed=len(gone),
        reopened=counts["reopened"],
        skipped=len(result.skipped),
    )


def _compare(saved: _PostingState | None, fingerprint: str) -> str:
    if saved is None:
        return "new"
    if saved.closed_at is not None:
        return "reopened"
    return "unchanged" if saved.fingerprint == fingerprint else "changed"


def _gone(state: _BoardState, result: NormalizeResult) -> list[str]:
    """List the open postings that have really left the board (ADR-0007b).

    A posting that couldn't be read is still there. If one of those has no id,
    it could be any of them, so none count as gone.
    """
    still_there = {posting.source_id for posting in result.postings}
    for skip in result.skipped:
        if skip.deliberate:
            continue
        if skip.source_id is None:
            return []
        still_there.add(skip.source_id)
    return sorted(state.open_ids() - still_there)


def _fingerprint(posting: JobPosting) -> str:
    content = posting.model_dump_json(exclude={"retrieved_at"})
    return hashlib.sha256(content.encode()).hexdigest()


def _read_state(store: Store, seed: Seed) -> _BoardState:
    path = _state_path(seed)
    content = store.read(path)
    if content is None:
        return _BoardState()
    try:
        return _BoardState.model_validate_json(content)
    except ValidationError as error:
        msg = f"{path} isn't a state file: {describe(error)}"
        raise StorageError(msg) from error


def _read_posting(store: Store, path: str) -> dict[str, Any]:
    """Read a saved posting as plain JSON.

    That way an older file can still be closed after the posting model has changed.
    """
    content = store.read(path)
    if content is None:
        msg = f"{path} is missing, but it was saved"
        raise StorageError(msg)
    document: dict[str, Any] = json.loads(content)
    return document


def _close(store: Store, path: str, document: dict[str, Any], when: datetime) -> None:
    """Mark a saved posting closed, in its JSON and for the search indexer."""
    closed_at = when.isoformat().replace("+00:00", "Z")
    store.write(path, _encode(document | {"closed_at": closed_at}), metadata=_CLOSED)


def _encode(document: object) -> bytes:
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()


def _raw_path(seed: Seed, when: datetime) -> str:
    return f"{_raw_folder(seed)}/{when:%Y%m%dT%H%M%SZ}.json.gz"


def _raw_folder(seed: Seed) -> str:
    return f"raw/{seed.board}/{seed.board_token}"


def _posting_path(seed: Seed, source_id: str) -> str:
    name = quote(source_id, safe="")
    return f"{_postings_folder(seed)}/{name}.json"


def _postings_folder(seed: Seed) -> str:
    return f"postings/{seed.board}/{seed.board_token}"


def _state_path(seed: Seed) -> str:
    return f"state/{seed.board}/{seed.board_token}.json"
