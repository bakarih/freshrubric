import copy
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from freshrubric.postings import CompensationRange
from freshrubric.sources.greenhouse import normalize

FIXTURE = Path(__file__).parents[2] / "fixtures" / "greenhouse" / "jobs.json"
RETRIEVED = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
BOARD = "quillfeather"


@pytest.fixture
def payload() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text())
    return data


def run(payload: object, company: str = "Quillfeather Labs (seed)") -> Any:
    return normalize(
        payload, board_token=BOARD, company=company, retrieved_at=RETRIEVED
    )


def test_every_fixture_job_normalizes(payload: dict[str, Any]) -> None:
    result = run(payload)
    assert result.skipped == ()
    assert [p.id for p in result.postings] == [
        "greenhouse:quillfeather:4100001",
        "greenhouse:quillfeather:4100002",
        "greenhouse:quillfeather:4100003",
    ]


def test_maps_core_fields(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert posting.board == "greenhouse"
    assert posting.board_token == BOARD
    assert posting.source_id == "4100001"
    assert posting.title == "Platform Engineer, Data Ingestion"
    assert posting.company == "Quillfeather Labs"
    assert str(posting.url) == "https://quillfeather.example/jobs/search?gh_jid=4100001"
    assert posting.apply_url is None
    assert posting.department == "1201 Platform Engineering"
    assert posting.team is None
    assert posting.retrieved_at == RETRIEVED


def test_board_has_no_workplace_employment_or_about(
    payload: dict[str, Any],
) -> None:
    for posting in run(payload).postings:
        assert posting.workplace_type is None
        assert posting.employment_type is None
        assert posting.company_about is None


def test_a_pay_range_becomes_compensation(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert posting.compensation == (
        CompensationRange(
            kind="salary",
            currency="EUR",
            min_amount=Decimal("62000"),
            max_amount=Decimal("86500"),
            summary="Portugal Salary Range",
        ),
    )


def test_several_ranges_keep_their_order_and_currencies(
    payload: dict[str, Any],
) -> None:
    compensation = run(payload).postings[1].compensation
    assert [(c.currency, c.min_amount, c.max_amount) for c in compensation] == [
        ("EUR", Decimal("41000"), Decimal("56000")),
        ("GBP", Decimal("39000"), Decimal("52000")),
        ("USD", Decimal("45.50"), Decimal("61.25")),
        ("USD", Decimal("50000"), Decimal("50000")),
    ]
    assert compensation[1].summary == "United Kingdom Annual Base Pay Range"


def test_no_pay_period_is_guessed(payload: dict[str, Any]) -> None:
    # Greenhouse doesn't say yearly or hourly, and both occur (ADR-0006f).
    for posting in run(payload).postings:
        assert all(c.interval is None for c in posting.compensation)


def test_the_blurb_is_not_stored(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert "base salary range for this role" not in posting.model_dump_json()


@pytest.mark.parametrize("ranges", ["absent", None, []])
def test_no_pay_ranges_means_no_compensation(
    payload: dict[str, Any], ranges: object
) -> None:
    job = payload["jobs"][0]
    if ranges == "absent":
        del job["pay_input_ranges"]
    else:
        job["pay_input_ranges"] = ranges
    assert run(payload).postings[0].compensation == ()
    # The fixture's third job has an empty list, as most real jobs do.
    assert run(payload).postings[2].compensation == ()


def test_a_range_with_missing_parts_keeps_what_it_has(
    payload: dict[str, Any],
) -> None:
    payload["jobs"][0]["pay_input_ranges"] = [{"max_cents": 7000000}]
    assert run(payload).postings[0].compensation == (
        CompensationRange(kind="salary", max_amount=Decimal("70000")),
    )


def test_an_upside_down_range_skips_the_job(payload: dict[str, Any]) -> None:
    payload["jobs"][0]["pay_input_ranges"][0]["min_cents"] = 9000000
    result = run(payload)
    assert [p.source_id for p in result.postings] == ["4100002", "4100003"]
    assert result.skipped[0].source_id == "4100001"


def test_timestamps_are_converted_to_utc(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert posting.posted_at == datetime(2026, 11, 6, 15, 32, 55, tzinfo=UTC)
    assert posting.updated_at == datetime(2026, 11, 19, 17, 12, 30, tzinfo=UTC)


def test_content_is_unescaped_once_to_html(payload: dict[str, Any]) -> None:
    posting = run(payload).postings[0]
    assert posting.description_html.startswith("<h2>Who we are</h2>")
    assert "R&amp;D" in posting.description_html


def test_description_text_is_readable(payload: dict[str, Any]) -> None:
    text = run(payload).postings[0].description_text
    assert text.startswith("Who we are\n\nAbout Quillfeather\n\n")
    assert "small R&D teams." in text
    assert "- Build ingestion jobs\n- Keep them boring" in text
    assert "<" not in text


def test_locations_combine_location_and_office_locations(
    payload: dict[str, Any],
) -> None:
    postings = run(payload).postings
    assert postings[0].locations == ("Lisbon, Portugal",)
    assert postings[1].locations == ("Porto, Portugal", "Braga, Portugal")
    assert postings[2].locations == ("Remote, United Kingdom",)


def test_first_department_is_used(payload: dict[str, Any]) -> None:
    postings = run(payload).postings
    assert postings[1].department == "Operations"
    assert postings[2].department is None


def test_company_falls_back_to_the_seed_name(payload: dict[str, Any]) -> None:
    jobs = payload["jobs"]
    del jobs[0]["company_name"]
    jobs[1]["company_name"] = "  "
    postings = run(payload).postings
    assert postings[0].company == "Quillfeather Labs (seed)"
    assert postings[1].company == "Quillfeather Labs (seed)"
    assert postings[2].company == "Quillfeather Labs"


def test_missing_optional_fields_are_tolerated(payload: dict[str, Any]) -> None:
    job = payload["jobs"][2]
    job["location"] = None
    job["first_published"] = None
    job["updated_at"] = None
    del job["content"]
    posting = run({"jobs": [job]}).postings[0]
    assert posting.locations == ()
    assert posting.posted_at is None
    assert posting.updated_at is None
    assert posting.description_html == ""
    assert posting.description_text == ""


def test_a_bad_job_is_skipped_and_the_rest_kept(payload: dict[str, Any]) -> None:
    payload["jobs"][1]["absolute_url"] = "not a url"
    result = run(payload)
    assert [p.source_id for p in result.postings] == ["4100001", "4100003"]
    assert len(result.skipped) == 1
    assert result.skipped[0].source_id == "4100002"
    assert "url" in result.skipped[0].reason


def test_a_naive_timestamp_is_skipped(payload: dict[str, Any]) -> None:
    payload["jobs"][0]["first_published"] = "2026-11-06T10:32:55"
    result = run(payload)
    assert result.skipped[0].source_id == "4100001"
    assert "first_published" in result.skipped[0].reason


@pytest.mark.parametrize(
    ("job", "source_id"),
    [
        ({"title": "No id"}, None),
        ("not an object", None),
        ({"id": 7, "absolute_url": "https://quillfeather.example/7"}, "7"),
    ],
)
def test_unreadable_jobs_are_skipped_with_what_id_there_is(
    job: object, source_id: str | None
) -> None:
    result = run({"jobs": [job]})
    assert result.postings == ()
    assert result.skipped[0].source_id == source_id
    assert result.skipped[0].reason


@pytest.mark.parametrize("bad", [{}, {"jobs": "nope"}, [], None])
def test_a_malformed_payload_raises(bad: object) -> None:
    with pytest.raises(ValidationError):
        run(bad)


def test_input_payload_is_not_mutated(payload: dict[str, Any]) -> None:
    before = copy.deepcopy(payload)
    run(payload)
    assert payload == before
