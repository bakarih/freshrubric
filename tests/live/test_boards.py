"""The live check of the three real job boards (ADR-0006d).

Only the test marked ``live`` uses the network, and the default run leaves it
out. The rest prove, offline, what makes the live test fail.
"""

import os
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest

from freshrubric.postings import JobPosting, NormalizeResult, SkippedPosting
from freshrubric.seeds import Seed, load_seeds
from freshrubric.sources.fetch import fetch_board
from freshrubric.sources.http import BoardUnavailableError, build_client

# One board per provider, all from the seed list.
LIVE_BOARDS = {
    ("greenhouse", "gitlab"),
    ("lever", "palantir"),
    ("ashby", "linear"),
}
LIVE_SEEDS = [
    s
    for s in load_seeds()
    if (s.board, s.board_token) in LIVE_BOARDS and not s.left_out
]
MAX_SKIPPED_SHARE = 0.05


def find_problems(result: NormalizeResult) -> list[str]:
    """Say what in a board's result means its response shape has changed."""
    problems: list[str] = []
    if not result.postings:
        problems.append("no postings normalized")
    skipped = len(result.skipped)
    total = len(result.postings) + skipped
    if skipped > total * MAX_SKIPPED_SHARE:
        reason = result.skipped[0].reason
        problems.append(f"{skipped} of {total} skipped, first reason: {reason}")
    repeated = len(result.postings) - len({p.id for p in result.postings})
    if repeated:
        problems.append(f"repeated ids: {repeated}")
    not_utc = sum(
        any(
            when is not None and when.utcoffset() != timedelta(0)
            for when in (p.posted_at, p.updated_at, p.retrieved_at)
        )
        for p in result.postings
    )
    if not_utc:
        problems.append(f"postings with a timestamp outside UTC: {not_utc}")
    return problems


def jobs_without_pay_key(payload: object) -> int:
    """Count the Greenhouse jobs that no longer carry ``pay_input_ranges``."""
    assert isinstance(payload, dict)
    return sum("pay_input_ranges" not in job for job in payload["jobs"])


@pytest.mark.live
@pytest.mark.parametrize("seed", LIVE_SEEDS, ids=lambda s: f"{s.board}-{s.board_token}")
def test_a_real_board_still_normalizes(
    seed: Seed, capsys: pytest.CaptureFixture[str]
) -> None:
    responses: list[httpx.Response] = []
    with build_client() as client:
        client.event_hooks = {"response": [responses.append]}
        try:
            result = fetch_board(seed, client, retrieved_at=datetime.now(UTC))
        except BoardUnavailableError as error:
            if os.environ.get("GITHUB_ACTIONS"):
                with capsys.disabled():
                    print(f"\n::warning title=Job board unavailable::{error}")
            pytest.skip(f"board unavailable: {error}")
    assert find_problems(result) == []
    if seed.board == "greenhouse":
        # The listing's pay parameter is undocumented (ADR-0006f).
        assert jobs_without_pay_key(responses[-1].json()) == 0


def test_one_live_board_per_provider() -> None:
    assert sorted(s.board for s in LIVE_SEEDS) == ["ashby", "greenhouse", "lever"]


def result_of(good: int, bad: int = 0) -> NormalizeResult:
    when = datetime(2026, 12, 25, tzinfo=UTC)
    site = "acme"
    return NormalizeResult(
        postings=tuple(
            JobPosting(
                id=f"lever:{site}:{n}",
                board="lever",
                board_token=site,
                source_id=str(n),
                title="Engineer",
                company="Acme",
                url=f"https://acme.example/{n}",  # type: ignore[arg-type]
                posted_at=when,
                description_html="",
                description_text="",
                retrieved_at=when,
            )
            for n in range(good)
        ),
        skipped=tuple(
            SkippedPosting(source_id=str(n), reason="title: Field required")
            for n in range(bad)
        ),
    )


@pytest.mark.parametrize(("good", "bad"), [(1, 0), (95, 5)])
def test_a_healthy_result_has_no_problems(good: int, bad: int) -> None:
    assert find_problems(result_of(good, bad)) == []


def test_an_empty_result_is_a_problem() -> None:
    assert find_problems(result_of(0)) == ["no postings normalized"]


def test_too_many_skipped_postings_is_a_problem() -> None:
    assert find_problems(result_of(94, 6)) == [
        "6 of 100 skipped, first reason: title: Field required"
    ]


def test_a_repeated_id_is_a_problem() -> None:
    result = result_of(2)
    doubled = result.model_copy(update={"postings": result.postings * 2})
    assert find_problems(doubled) == ["repeated ids: 2"]


@pytest.mark.parametrize("field", ["posted_at", "updated_at", "retrieved_at"])
def test_a_timestamp_outside_utc_is_a_problem(field: str) -> None:
    eastern = datetime(2026, 12, 25, tzinfo=timezone(timedelta(hours=-5)))
    posting = result_of(1).postings[0].model_copy(update={field: eastern})
    result = NormalizeResult(postings=(), skipped=())
    result = result.model_copy(update={"postings": (posting,)})
    assert find_problems(result) == ["postings with a timestamp outside UTC: 1"]


def test_counts_greenhouse_jobs_without_the_pay_key() -> None:
    jobs = [{"id": 1, "pay_input_ranges": []}, {"id": 2}, {"id": 3}]
    assert jobs_without_pay_key({"jobs": jobs}) == 2
    assert jobs_without_pay_key({"jobs": jobs[:1]}) == 0
