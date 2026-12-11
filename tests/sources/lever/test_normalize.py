import copy
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from freshrubric.postings import CompensationRange
from freshrubric.sources.lever import normalize

FIXTURE = Path(__file__).parents[2] / "fixtures" / "lever" / "postings.json"
RETRIEVED = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
BOARD = "harborlight"


@pytest.fixture
def payload() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(FIXTURE.read_text())
    return data


def run(payload: object) -> Any:
    return normalize(
        payload,
        board_token=BOARD,
        company="Harborlight Analytics",
        retrieved_at=RETRIEVED,
    )


def test_every_fixture_posting_normalizes(payload: list[dict[str, Any]]) -> None:
    result = run(payload)
    assert result.skipped == ()
    assert [p.id for p in result.postings] == [
        "lever:harborlight:0b5d6f4e-1a2b-4c3d-8e9f-a0b1c2d3e4f5",
        "lever:harborlight:1c6e7a5f-2b3c-4d4e-9f0a-b1c2d3e4f5a6",
        "lever:harborlight:2d7f8b6a-3c4d-4e5f-a0b1-c2d3e4f5a6b7",
    ]


def test_maps_core_fields(payload: list[dict[str, Any]]) -> None:
    posting = run(payload).postings[1]
    assert posting.board == "lever"
    assert posting.board_token == BOARD
    assert posting.title == "Customer Success Manager"
    assert posting.company == "Harborlight Analytics"
    assert str(posting.url).endswith("/1c6e7a5f-2b3c-4d4e-9f0a-b1c2d3e4f5a6")
    assert str(posting.apply_url).endswith("/apply")
    assert posting.department == "Customer Success"
    assert posting.team == "Customer Success Team"
    assert posting.updated_at is None
    assert posting.retrieved_at == RETRIEVED


def test_created_at_epoch_ms_becomes_utc(payload: list[dict[str, Any]]) -> None:
    posting = run(payload).postings[0]
    assert posting.posted_at == datetime(2026, 8, 11, 17, 38, 11, 368000, tzinfo=UTC)


def test_workplace_type_maps_and_unspecified_stays_empty(
    payload: list[dict[str, Any]],
) -> None:
    assert [p.workplace_type for p in run(payload).postings] == [
        "hybrid",
        "onsite",
        None,
    ]


def test_commitment_maps_to_employment_type(payload: list[dict[str, Any]]) -> None:
    assert [p.employment_type for p in run(payload).postings] == [
        "full_time",
        "full_time",
        None,
    ]


def test_locations_merge_location_and_all_locations(
    payload: list[dict[str, Any]],
) -> None:
    postings = run(payload).postings
    assert postings[0].locations == ("Dublin, Ireland",)
    assert postings[2].locations == ("Cork, Ireland", "Galway, Ireland")


def test_description_joins_body_lists_and_additional(
    payload: list[dict[str, Any]],
) -> None:
    posting = run(payload).postings[0]
    assert posting.description_html.startswith("<div><strong><span")
    assert "<h3>What you&#x27;ll need</h3>" in posting.description_html
    assert posting.description_text == (
        "Charting Every Harbor\n\n"
        "Harborlight maps shipping routes for small ports.\n\n"
        "The Role\n\n"
        "You will own our ingestion services.\n\n"
        "What you'll need\n\n"
        "- Three years of Python\n"
        "- Comfort with on-call\n\n"
        "Harborlight welcomes applicants with a current right to work in Ireland."
    )


def test_opening_is_the_company_about(payload: list[dict[str, Any]]) -> None:
    postings = run(payload).postings
    assert postings[0].company_about == (
        "Charting Every Harbor\n\nHarborlight maps shipping routes for small ports."
    )
    assert postings[1].company_about is None


def test_salary_range_becomes_compensation(payload: list[dict[str, Any]]) -> None:
    postings = run(payload).postings
    assert postings[0].compensation == ()
    assert postings[1].compensation == (
        CompensationRange(
            kind="salary",
            currency="USD",
            min_amount=Decimal(85000),
            max_amount=Decimal(175000),
            interval="year",
        ),
    )


@pytest.mark.parametrize(
    ("interval", "expected"),
    [
        ("per-year-salary", "year"),
        ("per-month-salary", "month"),
        ("per-week-salary", "week"),
        ("per-day-wage", "day"),
        ("per-hour-wage", "hour"),
        ("one-time", "one_time"),
        ("per-fortnight", None),
        (None, None),
    ],
)
def test_salary_intervals_map(
    payload: list[dict[str, Any]], interval: str | None, expected: str | None
) -> None:
    posting = payload[1]
    posting["salaryRange"]["interval"] = interval
    assert run([posting]).postings[0].compensation[0].interval == expected


def test_salary_currency_is_uppercased_and_bounds_may_be_missing(
    payload: list[dict[str, Any]],
) -> None:
    posting = payload[1]
    posting["salaryRange"] = {"currency": "eur", "max": 90000}
    comp = run([posting]).postings[0].compensation[0]
    assert comp.currency == "EUR"
    assert comp.min_amount is None
    assert comp.max_amount == Decimal(90000)


def test_missing_optional_fields_are_tolerated(payload: list[dict[str, Any]]) -> None:
    posting = payload[2]
    for key in ("applyUrl", "workplaceType", "lists", "additional", "createdAt"):
        del posting[key]
    posting["categories"] = {}
    normalized = run([posting]).postings[0]
    assert normalized.apply_url is None
    assert normalized.posted_at is None
    assert normalized.locations == ()
    assert normalized.department is None
    assert normalized.team is None
    assert normalized.description_text == "Spend a summer on tide models."


def test_a_bad_posting_is_skipped_and_the_rest_kept(
    payload: list[dict[str, Any]],
) -> None:
    payload[0]["salaryRange"] = {"min": 2, "max": 1, "currency": "USD"}
    result = run(payload)
    assert len(result.postings) == 2
    assert result.skipped[0].source_id == "0b5d6f4e-1a2b-4c3d-8e9f-a0b1c2d3e4f5"
    assert "min_amount" in result.skipped[0].reason


@pytest.mark.parametrize(
    ("posting", "source_id"),
    [
        ({"text": "No id"}, None),
        (["not", "an", "object"], None),
        ({"id": "abc", "text": "No URL", "createdAt": 1}, "abc"),
    ],
)
def test_unreadable_postings_are_skipped(
    posting: object, source_id: str | None
) -> None:
    result = run([posting])
    assert result.postings == ()
    assert result.skipped[0].source_id == source_id


@pytest.mark.parametrize("bad", [{}, {"postings": []}, "nope", None])
def test_a_malformed_payload_raises(bad: object) -> None:
    with pytest.raises(ValidationError):
        run(bad)


def test_input_payload_is_not_mutated(payload: list[dict[str, Any]]) -> None:
    before = copy.deepcopy(payload)
    run(payload)
    assert payload == before
