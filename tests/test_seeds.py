import tomllib

import pytest
from pydantic import ValidationError

from freshrubric.seeds import Seed, load_seeds, parse_seeds

SITE = "harborlight"


def entry(board: str = "lever", token: str = SITE, company: str = "Harborlight") -> str:
    return (
        f'[[seeds]]\nboard = "{board}"\nboard_token = "{token}"\n'
        f'company = "{company}"\n'
    )


def test_the_checked_in_list() -> None:
    assert [(s.board, s.board_token, s.company) for s in load_seeds()] == [
        ("greenhouse", "stripe", "Stripe"),
        ("greenhouse", "airbnb", "Airbnb"),
        ("greenhouse", "gitlab", "GitLab"),
        ("lever", "palantir", "Palantir"),
        ("ashby", "ashby", "Ashby"),
        ("ashby", "linear", "Linear"),
        ("ashby", "openai", "OpenAI"),
        ("greenhouse", "anthropic", "Anthropic"),
        ("ashby", "mistral.ai", "Mistral"),
        ("ashby", "cohere", "Cohere"),
        ("ashby", "perplexity", "Perplexity"),
        ("greenhouse", "scaleai", "Scale AI"),
        ("greenhouse", "databricks", "Databricks"),
        ("greenhouse", "doordashusa", "DoorDash"),
        ("greenhouse", "coinbase", "Coinbase"),
        ("greenhouse", "reddit", "Reddit"),
        ("ashby", "notion", "Notion"),
        ("ashby", "ramp", "Ramp"),
    ]


def test_parses_an_entry() -> None:
    assert parse_seeds(entry()) == (
        Seed(board="lever", board_token=SITE, company="Harborlight"),
    )


def test_a_company_can_be_left_out() -> None:
    kept, left_out = parse_seeds(entry() + entry(board="ashby") + "left_out = true\n")
    assert not kept.left_out
    assert left_out.left_out


def test_a_seed_cannot_be_changed() -> None:
    seed = parse_seeds(entry())[0]
    with pytest.raises(ValidationError, match="frozen"):
        seed.company = "Other"  # type: ignore[misc]


@pytest.mark.parametrize("token", ["acme", "Acme-2", "acme.co", "a_b", "7"])
def test_plain_tokens_are_accepted(token: str) -> None:
    assert parse_seeds(entry(token=token))[0].board_token == token


@pytest.mark.parametrize(
    "token",
    ["", " acme", "a/b", "..", ".hidden", "a?x=1", "a#b", "a%2fb", "a:b", "acmé"],
)
def test_tokens_that_could_change_the_url_are_rejected(token: str) -> None:
    with pytest.raises(ValidationError, match="board_token"):
        parse_seeds(entry(token=token))


@pytest.mark.parametrize(
    ("text", "field"),
    [
        (entry(board="linkedin"), "board"),
        (entry(company="  "), "company"),
        (entry() + 'note = "hi"\n', "note"),
        ('[[seeds]]\nboard = "lever"\nboard_token = "acme"\n', "company"),
        ("", "seeds"),
        ("seeds = []\n", "seeds"),
    ],
)
def test_a_malformed_list_is_rejected(text: str, field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        parse_seeds(text)


def test_text_that_is_not_toml_is_rejected() -> None:
    with pytest.raises(tomllib.TOMLDecodeError):
        parse_seeds("[[seeds")


@pytest.mark.parametrize("repeat", ["harborlight", "HarborLight"])
def test_a_repeated_board_is_rejected(repeat: str) -> None:
    with pytest.raises(ValidationError, match=f"lever/{repeat} is listed twice"):
        parse_seeds(entry() + entry(token=repeat, company="Again"))


def test_the_same_token_on_two_boards_is_fine() -> None:
    assert len(parse_seeds(entry() + entry(board="ashby"))) == 2
