"""Choose the part of a posting that a caller may quote (ADR-0012h)."""

import re
from collections.abc import Iterator, Sequence
from typing import Final

_LINE: Final = re.compile(r"[^\n]+")
_SENTENCE: Final = re.compile(r"\S.*?(?:[.!?](?=\s)|$)")
_WORK_HEADING: Final = re.compile(
    r"you.ll|you will|responsibilit|requirement|qualification|what you|who you are"
    r"|looking for|the role|about you|your impact|experience"
)
_LEGAL: Final = re.compile(
    r"equal opportunity|accommodation|protected veteran|privacy (?:notice|policy)"
)
_LONGEST_HEADING: Final = 80

type _Span = tuple[int, int]


def choose_excerpt(text: str, skills: Sequence[str], *, longest: int) -> str:
    """Copy the most useful passage of a posting, word for word.

    The best passage names the most skills. After that it avoids legal text, starts
    where the posting describes the work, and holds the most list items. The first
    of equals wins.

    Args:
        text: The posting's description. It can't be blank.
        skills: The skills a caller asked about.
        longest: The most characters to copy.

    Returns:
        One unbroken piece of the text.
    """
    pieces = [span for line in _LINE.finditer(text) for span in _split(line, longest)]
    wanted = [_whole_word(skill) for skill in skills]
    passages = [
        text[start : _reach(pieces[first:], start + longest)]
        for first, (start, _) in enumerate(pieces)
    ]
    return max(passages, key=lambda passage: _worth(passage, wanted))


def count_skills(text: str, skills: Sequence[str]) -> int:
    """Count the skills that a posting names.

    Args:
        text: The posting's description.
        skills: The skills to look for, as whole words in any letter case.

    Returns:
        How many of them it names.
    """
    return sum(1 for skill in skills if _whole_word(skill).search(text))


def _worth(passage: str, wanted: Sequence[re.Pattern[str]]) -> tuple[int, ...]:
    lines = passage.casefold().split("\n")
    heading = len(lines[0]) <= _LONGEST_HEADING and not lines[0].startswith("- ")
    return (
        sum(1 for skill in wanted if skill.search(passage)),
        -len(_LEGAL.findall(passage.casefold())),
        int(heading and bool(_WORK_HEADING.search(lines[0]))),
        sum(1 for line in lines if line.startswith("- ")),
    )


def _whole_word(skill: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)


def _reach(pieces: Sequence[_Span], limit: int) -> int:
    """Find where the last piece that fits before the limit ends."""
    return max(end for _, end in pieces if end <= limit)


def _split(line: re.Match[str], longest: int) -> Iterator[_Span]:
    """Give a line whole, or by sentence, or cut between words when it must be."""
    text = line.string
    if len(line[0].strip()) <= longest:
        sentences = [line]
    else:
        sentences = list(_SENTENCE.finditer(text, *line.span()))
    # One word can be longer than the limit. Only then is a word cut.
    fitting = re.compile(rf"\S.{{0,{longest - 1}}}(?=\s|$)|\S{{1,{longest}}}")
    for sentence in sentences:
        for piece in fitting.finditer(text, *sentence.span()):
            yield piece.start(), piece.start() + len(piece[0].rstrip())
