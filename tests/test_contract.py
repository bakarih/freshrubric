import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from freshrubric.contract import (
    Awake,
    Failure,
    Found,
    Lookup,
    PostingExcerpt,
)

EXAMPLES = Path(__file__).parents[1] / "docs" / "contract" / "v1" / "examples"
PATHS = sorted(EXAMPLES.glob("*.json"))

ANSWERS: dict[tuple[str, int], type[BaseModel]] = {
    ("POST /v1/retrieve", 200): Found,
    ("POST /v1/retrieve", 400): Failure,
    ("POST /v1/retrieve", 503): Failure,
    ("GET /v1/health", 200): Awake,
    ("GET /v1/health", 503): Failure,
}
# Azure sends these before freshrubric runs, so there's no body to rely on.
FROM_AZURE = {("POST /v1/retrieve", 401), ("POST /v1/retrieve", 429)}


def read(path: Path) -> dict[str, Any]:
    example: dict[str, Any] = json.loads(path.read_text())
    return example


@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.stem)
def test_an_example_answer_is_exactly_what_the_contract_sends(path: Path) -> None:
    example = read(path)
    if (example["call"], example["status"]) in FROM_AZURE:
        assert example["response"] is None
        return
    answer = ANSWERS[example["call"], example["status"]]
    sent = answer.model_validate(example["response"])
    assert sent.model_dump(mode="json", by_alias=True) == example["response"]


@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.stem)
def test_an_example_request_is_accepted_unless_it_shows_a_refusal(path: Path) -> None:
    example = read(path)
    if example["call"] == "GET /v1/health":
        assert example["request"] is None
    elif example["status"] == 400:
        with pytest.raises(ValidationError):
            Lookup.model_validate(example["request"])
    else:
        Lookup.model_validate(example["request"])


def test_every_documented_answer_has_an_example() -> None:
    shown = {(read(path)["call"], read(path)["status"]) for path in PATHS}
    assert shown == {*ANSWERS, *FROM_AZURE}


def test_the_examples_include_an_empty_list_and_an_undated_posting() -> None:
    found = [read(p)["response"] for p in PATHS if "postings" in (p.read_text())]
    answers = [Found.model_validate(answer) for answer in found]
    assert any(not answer.postings for answer in answers)
    assert any(p.posted_at is None for answer in answers for p in answer.postings)


def test_the_examples_name_no_real_site() -> None:
    for path in PATHS:
        for posting in (read(path)["response"] or {}).get("postings", []):
            assert posting["url"].startswith("https://jobs.example.com/")


def test_only_the_role_is_required() -> None:
    lookup = Lookup.model_validate({"role": "  Account Executive "})
    assert lookup == Lookup(role="Account Executive", level=None, skills=(), limit=5)


@pytest.mark.parametrize(
    "change",
    [
        {"role": None},
        {"role": "x"},
        {"role": "  x  "},
        {"role": "x" * 121},
        {"level": "guru"},
        {"skills": ["Python"] * 9},
        {"skills": ["x" * 61]},
        {"skills": [" "]},
        {"limit": 0},
        {"limit": 9},
        {"limit": "5"},
        {"jobPost": "We are hiring"},
    ],
    ids=str,
)
def test_a_request_that_breaks_a_rule_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Lookup.model_validate({"role": "Account Executive", **change})


def test_the_longest_request_is_accepted() -> None:
    lookup = Lookup.model_validate(
        {
            "role": "x" * 120,
            "level": "senior_manager",
            "skills": ["y" * 60] * 8,
            "limit": 8,
        }
    )
    assert len(lookup.skills) == 8


def posting(**change: object) -> dict[str, object]:
    return {
        "id": "lever:acme:1",
        "title": "Account Executive",
        "company": "Acme",
        "locations": [],
        "board": "lever",
        "url": "https://jobs.example.com/1",
        "postedAt": None,
        "excerpt": "You will sell.",
        **change,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"excerpt": "x" * 801},
        {"excerpt": ""},
        {"id": "acme-1"},
        {"id": "ashby:acme:1"},
        {"url": "javascript:alert(1)"},
        {"postedAt": "2026-12-02T00:00:00"},
    ],
    ids=str,
)
def test_a_posting_that_breaks_a_rule_is_never_sent(change: dict[str, object]) -> None:
    PostingExcerpt.model_validate(posting())
    with pytest.raises(ValidationError):
        PostingExcerpt.model_validate(posting(**change))


def test_an_answer_holds_at_most_eight_postings() -> None:
    answer = {"requestId": "r", "checkedAt": "2027-01-08T06:04:00Z"}
    Found.model_validate({**answer, "postings": [posting()] * 8})
    with pytest.raises(ValidationError):
        Found.model_validate({**answer, "postings": [posting()] * 9})
