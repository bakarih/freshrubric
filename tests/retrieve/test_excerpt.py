import pytest

from freshrubric.retrieve.excerpt import choose_excerpt

ABOUT = "Acme makes boxes for shops. " * 12
WORK = "\n".join(f"- Ship box number {n} to a happy shop" for n in range(1, 6))
NEEDS = "- Know SQL well\n- Write in C++ every week\n- Lead account renewals"
LEGAL = "Acme is an equal opportunity employer. We value SQL."
POSTING = (
    f"{ABOUT.strip()}\n\nWhat you\u2019ll do\n\n{WORK}\n\n"
    f"Requirements\n\n{NEEDS}\n\nPerks\n\n{ABOUT.strip()}\n\n{LEGAL}"
)


def test_an_excerpt_starts_with_the_work_and_not_the_company() -> None:
    excerpt = choose_excerpt(POSTING, (), longest=300)
    assert excerpt.startswith("What you\u2019ll do")
    assert "Ship box number 5" in excerpt


def test_an_excerpt_covers_as_many_skills_as_it_can() -> None:
    excerpt = choose_excerpt(POSTING, ("sql", "C++", "Welding"), longest=150)
    assert excerpt.startswith("Requirements")
    assert "SQL" in excerpt
    assert "C++" in excerpt


def test_a_skill_has_to_be_a_whole_word() -> None:
    text = "- Trust the process\n\n- Write Rust"
    assert choose_excerpt(text, ("Rust",), longest=20) == "- Write Rust"


def test_legal_text_is_a_last_resort() -> None:
    text = f"{LEGAL}\n\nWe use SQL here."
    assert choose_excerpt(text, ("SQL",), longest=60) == "We use SQL here."
    assert choose_excerpt(LEGAL, ("SQL",), longest=60) == LEGAL


@pytest.mark.parametrize("longest", [1, 7, 40, 150, 800, 5000])
def test_an_excerpt_is_always_an_exact_piece_within_the_limit(longest: int) -> None:
    long_line = "word " * 300 + "x" * 900 + ". Next sentence! 😀 And more."
    for text in (POSTING, long_line, "  short  ", " \n\t\nafter blank lines"):
        excerpt = choose_excerpt(text, ("SQL",), longest=longest)
        assert excerpt
        assert excerpt in text
        assert excerpt == excerpt.strip()
        assert len(excerpt) <= longest


def test_a_long_paragraph_is_cut_between_sentences() -> None:
    text = "One two three. Four five six. Seven SQL eight."
    excerpt = choose_excerpt(text, ("SQL",), longest=32)
    assert excerpt == "Four five six. Seven SQL eight."
