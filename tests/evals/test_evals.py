import pytest
from pydantic import ValidationError

from freshrubric.evals.report import render_report
from freshrubric.evals.roles import Role, load_roles, parse_roles
from freshrubric.evals.run import Result, evaluate, longest_copy
from freshrubric.generate.citations import Source
from tests.generate.fakes import FakeModel, draft, line
from tests.search.fakes import FakeService, refusal


def job(number: int, title: str, text: str) -> dict[str, object]:
    return {
        "id": f"lever:acme:{number}",
        "title": title,
        "company": "Acme",
        "locations": [],
        "url": f"https://jobs.example.com/{number}",
        "description_text": text,
    }


BACKEND = Role(role="backend engineer", fits=("backend", "Server"))
JOBS = [
    job(1, "Senior BACKEND Engineer", "You will build APIs in Python every day."),
    job(2, "Server Developer", "You run our queues."),
    job(3, "Chef", "You cook lunch."),
]


def test_a_role_is_scored_on_sources_citations_copying_and_tokens() -> None:
    service = FakeService()
    service.found = JOBS
    good = [
        line(text, "build APIs in Python")
        for text in ("Will build APIs in Go", "Know Python", "Work daily")
    ]
    bad = line("Lead people", "lead many people")
    model = FakeModel(
        draft(requirements=[*good, bad]),
        draft(requirements=[line("Run queues", "run our queues", source=2)]),
    )
    [result] = evaluate([BACKEND], service, model.writer())
    assert result == Result(
        role="backend engineer",
        sources=3,
        fitting=2,
        lines=4,
        passed_first=3,
        dropped=0,
        longest_copy=4,
        most_from_one=3,
        input_tokens=2000,
        output_tokens=200,
    )


def test_a_role_that_fails_does_not_stop_the_others() -> None:
    service = FakeService()
    service.found = JOBS
    good = draft(requirements=[line("Know Go", "build APIs in Python")])
    model = FakeModel(403, good)
    first, second = evaluate([BACKEND, BACKEND], service, model.writer())
    assert first.error is not None
    assert "couldn't use the chat model" in first.error
    assert (first.sources, first.lines) == (3, 0)
    assert second.error is None


def test_a_search_that_fails_is_reported_too() -> None:
    service = FakeService()
    service.fail_with = refusal(403)
    [result] = evaluate([BACKEND], service, FakeModel().writer())
    assert result.error is not None
    assert "couldn't search" in result.error


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Build APIs, in Python!", 4),
        ("You run queues", 2),
        ("Nothing alike", 0),
        ("", 0),
    ],
)
def test_the_longest_copy_is_counted_in_words(text: str, words: int) -> None:
    source = Source(
        id="x", title="", company="", url="", text="You build\nAPIs in Python. You run."
    )
    assert longest_copy(text, [source]) == words


def test_the_report_adds_everything_up() -> None:
    good = Result(
        role="backend engineer",
        sources=8,
        fitting=6,
        lines=10,
        passed_first=9,
        dropped=1,
        longest_copy=5,
        most_from_one=7,
        input_tokens=1_000_000,
        output_tokens=100_000,
    )
    broken = Result(role="chef", error="no open jobs match 'chef'")
    shown = render_report([good, broken]).splitlines()
    assert shown[0].split() == [
        *("role", "sources", "that", "fit", "lines", "passed"),
        *("dropped", "most", "from", "one", "longest", "copy"),
    ]
    assert shown[1].split() == [
        "backend",
        "engineer",
        "6/8",
        "9/10",
        "1",
        "7/9",
        "5",
        "words",
    ]
    assert shown[2] == "chef: no open jobs match 'chef'"
    assert shown[4:] == [
        "Sources that fit the role: 6 of 8 (75%)",
        "Lines that passed the checks the first time: 9 of 10 (90%)",
        "Lines dropped: 1",
        "Most lines from one posting, on average: 78%",
        "Longest run of words copied from a posting: 5",
        "Tokens: 1,000,000 in, 100,000 out, about $1.32 at Azure's prices",
    ]


def test_a_report_where_everything_failed_has_no_percentages() -> None:
    shown = render_report([Result(role="chef", error="no")])
    assert "Sources that fit the role: 0 of 0\n" in shown


def test_the_real_list_of_roles_loads() -> None:
    roles = load_roles()
    assert len(roles) == 16
    assert len({role.role for role in roles}) == 16


@pytest.mark.parametrize(
    "text",
    [
        "",
        '[[roles]]\nrole = "chef"\nfits = []',
        '[[roles]]\nrole = " "\nfits = ["chef"]',
        '[[roles]]\nrole = "chef"\nfits = ["chef"]\nextra = 1',
    ],
)
def test_a_bad_list_of_roles_is_refused(text: str) -> None:
    with pytest.raises(ValidationError):
        parse_roles(text)
