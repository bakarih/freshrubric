import copy
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from freshrubric.postings import CompensationRange
from freshrubric.sources.ashby import normalize

FIXTURE = Path(__file__).parents[2] / "fixtures" / "ashby" / "job_board.json"
RETRIEVED = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
BOARD = "tindercove"


@pytest.fixture
def payload() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text())
    return data


def run(payload: object) -> Any:
    return normalize(
        payload, board_token=BOARD, company="Tindercove", retrieved_at=RETRIEVED
    )


def test_every_fixture_job_normalizes(payload: dict[str, Any]) -> None:
    result = run(payload)
    assert result.skipped == ()
    assert [p.id for p in result.postings] == [
        "ashby:tindercove:3a8e9c7b-4d5e-4f60-b1c2-d3e4f5a6b7c8",
        "ashby:tindercove:8f3d41c0-92a3-44b5-a6b7-c8d9e0f1a2b3",
        "ashby:tindercove:904e52d1-a3b4-45c6-b7c8-d9e0f1a2b3c4",
    ]


def test_maps_core_fields(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert posting.board == "ashby"
    assert posting.board_token == BOARD
    assert posting.title == "Engineering Manager - EU"
    assert posting.company == "Tindercove"
    assert str(posting.url).endswith("/3a8e9c7b-4d5e-4f60-b1c2-d3e4f5a6b7c8")
    assert str(posting.apply_url).endswith("/application")
    assert posting.department == "Engineering"
    assert posting.team == "EMEA Engineering"
    assert posting.employment_type == "full_time"
    assert posting.posted_at == datetime(2024, 3, 4, 14, 29, 8, 532000, tzinfo=UTC)
    assert posting.updated_at is None
    assert posting.company_about is None
    assert posting.retrieved_at == RETRIEVED


def test_workplace_type_comes_from_workplace_type_not_is_remote(
    payload: dict[str, Any],
) -> None:
    postings = run(payload).postings
    assert payload["jobs"][1]["isRemote"] is True
    assert [p.workplace_type for p in postings] == ["remote", "hybrid", "onsite"]


def test_unknown_workplace_type_stays_empty(payload: dict[str, Any]) -> None:
    job = payload["jobs"][0]
    job["workplaceType"] = None
    assert run({"jobs": [job]}).postings[0].workplace_type is None


def test_locations_merge_primary_and_secondary(payload: dict[str, Any]) -> None:
    postings = run(payload).postings
    assert postings[0].locations == ("Remote - European Union", "Spain", "Italy")
    assert postings[1].locations == ("Lisbon",)
    assert postings[2].locations == ("New York", "Toronto")


def test_description_uses_the_boards_html_and_plain_text(
    payload: dict[str, Any],
) -> None:
    posting = run(payload).postings[0]
    assert posting.description_html.startswith('<p style="min-height:1.5em">Hi')
    assert posting.description_text == (
        "Hi 👋 I\N{RIGHT SINGLE QUOTATION MARK}m Rowan "
        "https://tindercove.example/team/rowan, and I run engineering in Europe.\n\n"
        "What you\N{RIGHT SINGLE QUOTATION MARK}ll do\n\n"
        "Lead a team of six\n\n"
        "Hire carefully"
    )


def test_description_text_falls_back_to_the_html(payload: dict[str, Any]) -> None:
    job = payload["jobs"][2]
    job["descriptionPlain"] = "  "
    assert run({"jobs": [job]}).postings[0].description_text == "Sell calm tools."


def test_summary_components_become_compensation(payload: dict[str, Any]) -> None:
    postings = run(payload).postings
    assert postings[0].compensation == (
        CompensationRange(kind="equity"),
        CompensationRange(
            kind="salary",
            currency="EUR",
            min_amount=Decimal(150000),
            max_amount=Decimal(250000),
            interval="year",
        ),
        CompensationRange(kind="bonus", currency="EUR", interval="year"),
    )
    assert postings[2].compensation == (
        CompensationRange(
            kind="salary",
            currency="USD",
            min_amount=Decimal(120000),
            max_amount=Decimal(140000),
            interval="year",
        ),
        CompensationRange(kind="equity", currency="USD", interval="year"),
        CompensationRange(kind="commission", interval="year"),
    )


def test_equity_percentages_are_not_stored_as_amounts(
    payload: dict[str, Any],
) -> None:
    equity = run(payload).postings[0].compensation[0]
    assert payload["jobs"][0]["compensation"]["summaryComponents"][0]["maxValue"]
    assert equity.min_amount is None
    assert equity.max_amount is None


def test_empty_compensation_gives_no_ranges(payload: dict[str, Any]) -> None:
    assert run(payload).postings[1].compensation == ()


def test_compensation_is_dropped_when_the_board_says_not_to_display_it(
    payload: dict[str, Any],
) -> None:
    job = payload["jobs"][0]
    job["shouldDisplayCompensationOnJobPostings"] = False
    assert run({"jobs": [job]}).postings[0].compensation == ()


@pytest.mark.parametrize(
    ("raw", "kind"),
    [
        ("Salary", "salary"),
        ("Bonus", "bonus"),
        ("Commission", "commission"),
        ("EquityPercentage", "equity"),
        ("EquityCashValue", "equity"),
        ("SigningStipend", "other"),
    ],
)
def test_compensation_types_map(payload: dict[str, Any], raw: str, kind: str) -> None:
    job = payload["jobs"][2]
    job["compensation"]["summaryComponents"] = [
        {"compensationType": raw, "interval": "1 YEAR", "currencyCode": "USD"}
    ]
    assert run({"jobs": [job]}).postings[0].compensation[0].kind == kind


@pytest.mark.parametrize(
    ("raw", "interval"),
    [
        ("1 YEAR", "year"),
        ("1 MONTH", "month"),
        ("1 WEEK", "week"),
        ("1 DAY", "day"),
        ("1 HOUR", "hour"),
        ("NONE", None),
        ("2 WEEK", None),
        (None, None),
    ],
)
def test_compensation_intervals_map(
    payload: dict[str, Any], raw: str | None, interval: str | None
) -> None:
    job = payload["jobs"][2]
    job["compensation"]["summaryComponents"] = [
        {"compensationType": "Salary", "interval": raw, "currencyCode": "USD"}
    ]
    assert run({"jobs": [job]}).postings[0].compensation[0].interval == interval


def test_missing_optional_fields_are_tolerated(payload: dict[str, Any]) -> None:
    job = payload["jobs"][1]
    for key in (
        "applyUrl",
        "team",
        "department",
        "employmentType",
        "location",
        "secondaryLocations",
        "publishedAt",
        "compensation",
        "descriptionHtml",
        "descriptionPlain",
        "isListed",
        "shouldDisplayCompensationOnJobPostings",
    ):
        del job[key]
    posting = run({"jobs": [job]}).postings[0]
    assert posting.apply_url is None
    assert posting.locations == ()
    assert posting.posted_at is None
    assert posting.employment_type is None
    assert posting.compensation == ()
    assert posting.description_text == ""


def test_unlisted_jobs_are_skipped(payload: dict[str, Any]) -> None:
    payload["jobs"][1]["isListed"] = False
    result = run(payload)
    assert len(result.postings) == 2
    assert result.skipped[0].source_id == "8f3d41c0-92a3-44b5-a6b7-c8d9e0f1a2b3"
    assert "not listed" in result.skipped[0].reason
    assert result.skipped[0].deliberate


def test_a_bad_job_is_skipped_and_the_rest_kept(payload: dict[str, Any]) -> None:
    payload["jobs"][0]["publishedAt"] = "2024-03-04T14:29:08"
    result = run(payload)
    assert len(result.postings) == 2
    assert result.skipped[0].source_id == "3a8e9c7b-4d5e-4f60-b1c2-d3e4f5a6b7c8"
    assert "publishedAt" in result.skipped[0].reason
    assert not result.skipped[0].deliberate


@pytest.mark.parametrize(
    ("job", "source_id"),
    [
        ({"title": "No id"}, None),
        (42, None),
        ({"id": "abc", "title": "No URL"}, "abc"),
    ],
)
def test_unreadable_jobs_are_skipped(job: object, source_id: str | None) -> None:
    result = run({"jobs": [job]})
    assert result.postings == ()
    assert result.skipped[0].source_id == source_id


@pytest.mark.parametrize("bad", [{}, {"jobs": {}}, [], None])
def test_a_malformed_payload_raises(bad: object) -> None:
    with pytest.raises(ValidationError):
        run(bad)


def test_input_payload_is_not_mutated(payload: dict[str, Any]) -> None:
    before = copy.deepcopy(payload)
    run(payload)
    assert payload == before
