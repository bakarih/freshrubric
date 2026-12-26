"""Show a finished job description as Markdown, with its sources."""

from collections.abc import Iterator

from freshrubric.generate.writer import Written


def render(role: str, written: Written) -> str:
    """Lay out a job description, its citations and the postings behind them.

    Args:
        role: The role it describes, used as the heading.
        written: The job description and its sources.

    Returns:
        Markdown. Only postings that a line cites are listed.
    """
    return "\n".join(_lines(role, written))


def _lines(role: str, written: Written) -> Iterator[str]:
    draft = written.draft
    # Numbered by first use, so there are no gaps where a posting wasn't cited.
    # A dict keeps the order of the quotes and drops repeated ones.
    cited: dict[int, dict[str, None]] = {}
    yield from (f"# {role}", "", draft.summary, "")
    for heading, claims in (
        ("Responsibilities", draft.responsibilities),
        ("Requirements", draft.requirements),
        ("Nice to have", draft.nice_to_haves),
    ):
        if not claims:
            continue
        yield from (f"## {heading}", "")
        for claim in claims:
            cited.setdefault(claim.source, {})[claim.quote] = None
            yield f"- {claim.text} [{list(cited).index(claim.source) + 1}]"
        yield ""
    yield from ("## Sources", "")
    for number, (source_number, quotes) in enumerate(cited.items(), start=1):
        source = written.sources[source_number - 1]
        yield f"[{number}] {source.title} at {source.company}: {source.url}"
        yield from (f'    "{quote}"' for quote in quotes)
    yield ""
    yield (
        "Every quote was found in its posting. Whether it supports the line is "
        "for you to judge."
    )
    reason = (
        "failed the checks: a quote wasn't found, or its posting was cited too often."
    )
    if written.dropped == 1:
        yield f"1 line was left out because it {reason}"
    elif written.dropped:
        yield f"{written.dropped} lines were left out because they {reason}"
