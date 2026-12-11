"""Helpers shared by every board's normalizer."""

from collections.abc import Callable, Iterable
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from freshrubric.postings import JobPosting, NormalizeResult, SkippedPosting

_MAX_ERRORS_IN_REASON: Final = 3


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
            ``ValidationError`` when it can't.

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
                SkippedPosting(source_id=_source_id(item), reason=describe(error))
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


def _source_id(item: object) -> str | None:
    if isinstance(item, dict) and item.get("id") is not None:
        return str(item["id"])
    return None
