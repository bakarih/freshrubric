from freshrubric.generate.citations import Claim, Source
from freshrubric.generate.render import render
from freshrubric.generate.writer import Draft, Written

SOURCES = tuple(
    Source(
        id=f"lever:acme:{n}",
        title=f"Job {n}",
        company="Acme",
        url=f"https://jobs.example.com/{n}",
        text="",
    )
    for n in (1, 2, 3)
)


def written(*, dropped: int = 0, nice: tuple[Claim, ...] = ()) -> Written:
    return Written(
        draft=Draft(
            summary="A short summary.",
            responsibilities=(
                Claim(text="Run queues", source=3, quote="run our queues"),
                Claim(text="Build APIs", source=1, quote="build APIs"),
            ),
            requirements=(Claim(text="Know Go", source=3, quote="fluent in Go"),),
            nice_to_haves=nice,
        ),
        sources=SOURCES,
        failed_first=dropped,
        dropped=dropped,
        input_tokens=12_000,
        output_tokens=900,
    )


def test_lines_are_numbered_by_first_use_and_sources_show_their_quotes() -> None:
    assert render("Backend engineer", written()).splitlines() == [
        "# Backend engineer",
        "",
        "A short summary.",
        "",
        "## Responsibilities",
        "",
        "- Run queues [1]",
        "- Build APIs [2]",
        "",
        "## Requirements",
        "",
        "- Know Go [1]",
        "",
        "## Sources",
        "",
        "[1] Job 3 at Acme: https://jobs.example.com/3",
        '    "run our queues"',
        '    "fluent in Go"',
        "[2] Job 1 at Acme: https://jobs.example.com/1",
        '    "build APIs"',
        "",
        "Every quote was found in its posting. Whether it supports the line is "
        "for you to judge.",
    ]


def test_nice_to_haves_are_shown_when_there_are_any() -> None:
    nice = (Claim(text="Know Rust", source=2, quote="some Rust"),)
    shown = render("Backend engineer", written(nice=nice)).splitlines()
    assert shown[shown.index("## Nice to have") + 2] == "- Know Rust [3]"


def test_a_quote_used_twice_is_shown_once() -> None:
    nice = (Claim(text="Like queues", source=3, quote="run our queues"),)
    shown = render("Backend engineer", written(nice=nice))
    assert shown.count('"run our queues"') == 1


def test_dropped_lines_are_mentioned() -> None:
    one = render("Backend engineer", written(dropped=1)).splitlines()[-1]
    assert one.startswith("1 line was left out because its quote wasn't in")
    two = render("Backend engineer", written(dropped=2)).splitlines()[-1]
    assert two.startswith("2 lines were left out because their quotes weren't in")
