"""Try each role against the real model and measure the result (ADR-0011f)."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from freshrubric.evals.roles import Role
from freshrubric.generate.citations import Source
from freshrubric.generate.errors import GenerateError
from freshrubric.generate.sources import find_sources
from freshrubric.generate.writer import Writer, write
from freshrubric.search.errors import SearchError
from freshrubric.search.query import PostingsService


@dataclass(frozen=True)
class Result:
    """How one role went.

    Attributes:
        role: The role that was tried.
        sources: How many postings the search found.
        fitting: How many of them have a title that fits the role.
        lines: How many lines the model wrote the first time.
        passed_first: How many of those passed the citation check.
        dropped: How many lines were left out in the end.
        longest_copy: The longest run of words that a line shares with a posting.
        most_from_one: How many of the final lines cite the most cited posting.
        input_tokens: The tokens sent to the model.
        output_tokens: The tokens the model wrote.
        error: Why there's no job description, if there isn't one.
    """

    role: str
    sources: int = 0
    fitting: int = 0
    lines: int = 0
    passed_first: int = 0
    dropped: int = 0
    longest_copy: int = 0
    most_from_one: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def evaluate(
    roles: Iterable[Role], postings: PostingsService, writer: Writer
) -> Iterator[Result]:
    """Write a job description for each role and measure it, one at a time.

    Args:
        roles: The roles to try.
        postings: The index to search.
        writer: The model, from ``freshrubric.generate.writer.connect``.

    Yields:
        A result for each role, as soon as it's done. A role that fails has an
        ``error`` and doesn't stop the others.
    """
    for role in roles:
        sources: tuple[Source, ...] = ()
        fitting = 0
        try:
            sources = find_sources(postings, role.role)
            fitting = sum(_fits(source, role) for source in sources)
            written = write(role.role, sources, writer)
        except (SearchError, GenerateError) as error:
            yield Result(
                role=role.role, sources=len(sources), fitting=fitting, error=str(error)
            )
            continue
        draft = written.draft
        claims = [*draft.responsibilities, *draft.requirements, *draft.nice_to_haves]
        lines = len(claims) + written.dropped
        yield Result(
            role=role.role,
            sources=len(sources),
            fitting=fitting,
            lines=lines,
            passed_first=lines - written.failed_first,
            dropped=written.dropped,
            longest_copy=max(longest_copy(claim.text, sources) for claim in claims),
            most_from_one=max(Counter(claim.source for claim in claims).values()),
            input_tokens=written.input_tokens,
            output_tokens=written.output_tokens,
        )


def longest_copy(text: str, sources: Sequence[Source]) -> int:
    """Count the words in the longest passage that a text shares with a posting.

    Args:
        text: The text to look at.
        sources: The postings it could have been copied from.

    Returns:
        The number of words, ignoring letter case and punctuation.
    """
    words = _words(text)
    originals = [f" {' '.join(_words(source.text))} " for source in sources]
    longest = 0
    for start in range(len(words)):
        # Only a longer run than the best one so far is worth looking for.
        while start + longest < len(words) and any(
            f" {' '.join(words[start : start + longest + 1])} " in original
            for original in originals
        ):
            longest += 1
    return longest


def _fits(source: Source, role: Role) -> bool:
    title = f"{source.title} ".casefold()
    return any(word.casefold() in title for word in role.fits)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())
