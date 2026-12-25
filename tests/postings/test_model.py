from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from freshrubric.postings import (
    CompensationRange,
    JobPosting,
    NormalizeResult,
    SkippedPosting,
    posting_id,
)

RETRIEVED = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
EASTERN = timezone(timedelta(hours=-5))


def make(**overrides: Any) -> JobPosting:
    fields: dict[str, Any] = {
        "id": "greenhouse:acme:101",
        "board": "greenhouse",
        "board_token": "acme",
        "source_id": "101",
        "title": "Platform Engineer",
        "company": "Acme Robotics",
        "url": "https://acme.example/jobs/101",
        "retrieved_at": RETRIEVED,
    }
    fields.update(overrides)
    return JobPosting(**fields)


def test_posting_id_joins_board_token_and_source_id() -> None:
    assert posting_id("lever", "acme", "9f1c") == "lever:acme:9f1c"


def test_minimal_posting_has_empty_defaults() -> None:
    posting = make()
    assert posting.id == "greenhouse:acme:101"
    assert str(posting.url) == "https://acme.example/jobs/101"
    assert posting.locations == ()
    assert posting.compensation == ()
    assert posting.apply_url is None
    assert posting.workplace_type is None
    assert posting.description_text == ""


def test_id_must_match_its_parts() -> None:
    with pytest.raises(ValidationError, match="id must be"):
        make(id="greenhouse:acme:999")


@pytest.mark.parametrize("token", ["", "acme:corp", "acme corp"])
def test_board_token_rejects_empty_colon_or_space(token: str) -> None:
    with pytest.raises(ValidationError):
        make(board_token=token, id=f"greenhouse:{token}:101")


@pytest.mark.parametrize("source_id", ["", "1:2", "1 2"])
def test_source_id_rejects_empty_colon_or_space(source_id: str) -> None:
    with pytest.raises(ValidationError):
        make(source_id=source_id, id=f"greenhouse:acme:{source_id}")


def test_unknown_board_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(board="indeed", id="indeed:acme:101")


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make(salary="lots")


def test_posting_is_frozen() -> None:
    posting = make()
    with pytest.raises(ValidationError):
        posting.title = "Changed"


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make(retrieved_at=datetime(2026, 12, 10, 15, 0))  # noqa: DTZ001


def test_datetimes_are_converted_to_utc() -> None:
    posted = datetime(2026, 11, 19, 12, 12, 30, tzinfo=EASTERN)
    posting = make(
        posted_at=posted, updated_at=posted, retrieved_at=RETRIEVED.astimezone(EASTERN)
    )
    assert posting.posted_at == datetime(2026, 11, 19, 17, 12, 30, tzinfo=UTC)
    assert posting.posted_at is not None
    assert posting.posted_at.tzinfo is UTC
    assert posting.updated_at is not None
    assert posting.updated_at.tzinfo is UTC
    assert posting.retrieved_at.tzinfo is UTC


def test_locations_are_stripped_and_deduplicated_in_order() -> None:
    posting = make(locations=[" Berlin ", "Remote", "Berlin", "", "remote"])
    assert posting.locations == ("Berlin", "Remote", "remote")


def test_blank_optional_text_becomes_none() -> None:
    posting = make(department="  ", team="", company_about="\n")
    assert posting.department is None
    assert posting.team is None
    assert posting.company_about is None


def test_required_text_cannot_be_blank() -> None:
    with pytest.raises(ValidationError):
        make(title="   ")


def test_round_trips_through_json() -> None:
    posting = make(
        posted_at=RETRIEVED,
        locations=["Remote"],
        compensation=[
            CompensationRange(
                kind="salary",
                currency="EUR",
                min_amount=Decimal(150000),
                max_amount=Decimal(250000),
                interval="year",
            )
        ],
    )
    assert JobPosting.model_validate_json(posting.model_dump_json()) == posting


def test_compensation_range_accepts_open_ended_values() -> None:
    comp = CompensationRange(kind="equity", summary="Offers equity")
    assert comp.min_amount is None
    assert comp.max_amount is None
    assert comp.currency is None


def test_compensation_min_cannot_exceed_max() -> None:
    with pytest.raises(ValidationError, match="min_amount"):
        CompensationRange(kind="salary", min_amount=Decimal(2), max_amount=Decimal(1))


@pytest.mark.parametrize("currency", ["usd", "US", "USDX"])
def test_compensation_currency_is_an_iso_code(currency: str) -> None:
    with pytest.raises(ValidationError):
        CompensationRange(kind="salary", currency=currency)


def test_normalize_result_defaults_to_empty() -> None:
    result = NormalizeResult()
    assert result.postings == ()
    assert result.skipped == ()


def test_skipped_posting_records_why() -> None:
    skipped = SkippedPosting(source_id=None, reason="missing id")
    result = NormalizeResult(postings=(make(),), skipped=(skipped,))
    assert result.skipped[0].reason == "missing id"
    assert not result.skipped[0].deliberate
    assert result.postings[0].id == "greenhouse:acme:101"
