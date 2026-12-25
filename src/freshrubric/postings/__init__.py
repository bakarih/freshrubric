"""The common job posting model and the result type every normalizer returns."""

from freshrubric.postings.model import (
    Board,
    CompensationInterval,
    CompensationKind,
    CompensationRange,
    EmploymentType,
    JobPosting,
    NormalizeResult,
    SkippedPosting,
    UtcDatetime,
    WorkplaceType,
    posting_id,
)

__all__ = [
    "Board",
    "CompensationInterval",
    "CompensationKind",
    "CompensationRange",
    "EmploymentType",
    "JobPosting",
    "NormalizeResult",
    "SkippedPosting",
    "UtcDatetime",
    "WorkplaceType",
    "posting_id",
]
