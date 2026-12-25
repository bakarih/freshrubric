"""Helpers shared by every board's normalizer."""

import re
from collections.abc import Callable, Iterable
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from freshrubric.postings import (
    EmploymentType,
    JobPosting,
    NormalizeResult,
    SkippedPosting,
)

_MAX_ERRORS_IN_REASON: Final = 3
_NOT_LETTERS = re.compile(r"[^a-z]")
# Checked in order: "Full-time Intern" is an internship, not a full-time role.
_EMPLOYMENT_KEYWORDS: Final[tuple[tuple[str, EmploymentType], ...]] = (
    ("intern", "internship"),
    ("parttime", "part_time"),
    ("fulltime", "full_time"),
    ("contract", "contract"),
    ("temporary", "temporary"),
    ("fixedterm", "temporary"),
    ("seasonal", "temporary"),
)


class PostingSkippedError(Exception):
    """Raised by a normalizer to leave out a well-formed posting, with the reason."""


class WireModel(BaseModel):
    """Base for models of a board's raw payload.

    Unknown keys are ignored, so a board adding a field doesn't break ingestion.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")


def normalize_each(
    items: Iterable[object], build: Callable[[object], JobPosting]
) -> NormalizeResult:
    """Build a posting from each raw item, skipping the ones that fail validation.

    One malformed posting is reported in ``skipped`` instead of failing the
    whole board (ADR-0005).

    Args:
        items: The board's raw postings, one per item.
        build: Turns one raw item into a ``JobPosting``, raising
            ``ValidationError`` when it can't, or ``PostingSkippedError`` to
            leave a well-formed posting out on purpose.

    Returns:
        The postings that built cleanly and the ones that were skipped.
    """
    postings: list[JobPosting] = []
    skipped: list[SkippedPosting] = []
    for item in items:
        try:
            postings.append(build(item))
        except ValidationError as error:
            skipped.append(
                SkippedPosting(source_id=raw_source_id(item), reason=describe(error))
            )
        except PostingSkippedError as error:
            skipped.append(
                SkippedPosting(
                    source_id=raw_source_id(item), reason=str(error), deliberate=True
                )
            )
    return NormalizeResult(postings=tuple(postings), skipped=tuple(skipped))


def describe(error: ValidationError) -> str:
    """Summarize a validation error in one line, naming the failing fields.

    Args:
        error: The error to summarize.

    Returns:
        Up to three ``field: message`` pairs joined by ``; ``.
    """
    parts = [
        f"{'.'.join(str(part) for part in detail['loc']) or 'posting'}: {detail['msg']}"
        for detail in error.errors()[:_MAX_ERRORS_IN_REASON]
    ]
    return "; ".join(parts)


def raw_source_id(item: object) -> str | None:
    """Read a raw posting's own id, before it has been validated.

    Args:
        item: One raw posting, as decoded from JSON.

    Returns:
        The id as text, or ``None`` if the item has none.
    """
    if isinstance(item, dict) and item.get("id") is not None:
        return str(item["id"])
    return None


def employment_type_from(raw: str | None) -> EmploymentType | None:
    """Map a board's free-text employment type to ``EmploymentType``.

    Matching ignores case, spaces and punctuation, so ``Full-time``,
    ``FullTime`` and ``Regular Full Time (Salary)`` all map to ``full_time``.

    Args:
        raw: The board's employment type or commitment text.

    Returns:
        The matching type, or ``None`` when nothing matches, rather than a guess.
    """
    if raw is None:
        return None
    letters = _NOT_LETTERS.sub("", raw.lower())
    for keyword, employment_type in _EMPLOYMENT_KEYWORDS:
        if keyword in letters:
            return employment_type
    return None
