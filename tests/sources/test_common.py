import pytest

from freshrubric.postings import EmploymentType, JobPosting
from freshrubric.sources.common import (
    PostingSkippedError,
    employment_type_from,
    normalize_each,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Full-time", "full_time"),
        ("FullTime", "full_time"),
        ("Regular Full Time (Salary)", "full_time"),
        ("Part-time", "part_time"),
        ("PartTime", "part_time"),
        ("Internship", "internship"),
        ("Intern", "internship"),
        ("Full-time Intern", "internship"),
        ("Contract", "contract"),
        ("Contractor", "contract"),
        ("Temporary", "temporary"),
        ("Fixed-Term", "temporary"),
        ("Seasonal", "temporary"),
    ],
)
def test_known_employment_types_map(raw: str, expected: EmploymentType) -> None:
    assert employment_type_from(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "Remote", "Scholarship", "Template work"])
def test_unknown_employment_types_stay_empty(raw: str | None) -> None:
    assert employment_type_from(raw) is None


def test_normalize_each_reports_a_deliberate_skip() -> None:
    def build(item: object) -> JobPosting:
        raise PostingSkippedError("not wanted")

    result = normalize_each([{"id": 7}, "x"], build)
    assert result.postings == ()
    assert [(s.source_id, s.reason, s.deliberate) for s in result.skipped] == [
        ("7", "not wanted", True),
        (None, "not wanted", True),
    ]
