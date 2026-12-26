"""Check that a claim quotes a posting that was really retrieved (ADR-0011c)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# One word would match almost any posting, so it wouldn't show anything.
_FEWEST_WORDS: Final = 2
_PLAIN: Final = str.maketrans(
    dict.fromkeys("\u2018\u2019\u201c\u201d\u00ab\u00bb\"'", "'")
    | dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-")
)


@dataclass(frozen=True)
class Source:
    """A retrieved posting that claims can cite.

    Attributes:
        id: The posting's id (ADR-0005b).
        title: The job title.
        company: The company's display name.
        url: The public posting page.
        text: The description, as plain text.
    """

    id: str
    title: str
    company: str
    url: str
    text: str


class Claim(BaseModel):
    """One line of a job description, and the posting behind it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(description="The line, in your own words.")
    source: int = Field(description="The number of the posting that supports it.")
    quote: str = Field(
        description="A short passage copied exactly from that posting, "
        "without leaving anything out of the middle."
    )


def problem(claim: Claim, sources: Sequence[Source]) -> str | None:
    """Say what's wrong with a claim's citation.

    This proves that the quote is real, not that it supports the claim. Spacing,
    letter case, and the style of quotation marks and dashes don't count.

    Args:
        claim: The claim to check.
        sources: The postings the model was given. Claims count them from 1.

    Returns:
        What's wrong, or None when the source and the quote are both real.
    """
    if not 1 <= claim.source <= len(sources):
        return f"there is no source {claim.source}"
    quote = _plain(claim.quote).strip(" '.\u2026")
    if len(quote.split()) < _FEWEST_WORDS:
        return "the quote is too short"
    text = _plain(sources[claim.source - 1].text)
    if not re.search(rf"(?<!\w){re.escape(quote)}(?!\w)", text):
        return f"the quote isn't in source {claim.source}"
    return None


def _plain(text: str) -> str:
    return " ".join(text.translate(_PLAIN).casefold().split())
