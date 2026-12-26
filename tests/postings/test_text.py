import pytest

from freshrubric.postings.text import html_to_text, tidy_text

IMAGE = "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="


def test_paragraphs_become_separate_lines() -> None:
    html = "<p>First paragraph.</p><p>Second   paragraph.</p>"
    assert html_to_text(html) == "First paragraph.\n\nSecond paragraph."


def test_headings_and_breaks_start_new_lines() -> None:
    html = "<h3>About Acme</h3>We build robots.<br>Mostly friendly ones."
    assert html_to_text(html) == "About Acme\n\nWe build robots.\nMostly friendly ones."


def test_list_items_get_a_bullet() -> None:
    html = "<ul><li>Python</li><li> Azure </li></ul>"
    assert html_to_text(html) == "- Python\n- Azure"


def test_entities_and_nbsp_are_decoded() -> None:
    html = "<p>R&amp;D&nbsp;team &lt;3 &#8217;s</p>"
    assert html_to_text(html) == "R&D team <3 \N{RIGHT SINGLE QUOTATION MARK}s"


def test_script_and_style_content_is_dropped() -> None:
    html = "<style>p{color:red}</style><p>Kept</p><script>alert(1)</script>"
    assert html_to_text(html) == "Kept"


def test_inline_tags_keep_words_together() -> None:
    html = "<p>Work with <strong>real</strong> <a href='x'>data</a>.</p>"
    assert html_to_text(html) == "Work with real data."


def test_runs_of_blank_lines_collapse_to_one() -> None:
    html = "<div><p>One</p><br><br><br><p>Two</p></div>"
    assert html_to_text(html) == "One\n\nTwo"


@pytest.mark.parametrize("html", ["", "   ", "<p> </p>", "<br><br>"])
def test_empty_input_gives_empty_text(html: str) -> None:
    assert html_to_text(html) == ""


def test_plain_text_passes_through() -> None:
    assert html_to_text("Just text") == "Just text"


def test_newlines_in_the_markup_are_spaces() -> None:
    html = "<ul>\n<li>Build\n jobs</li>\n<li>Ship</li>\n</ul>\n<p>Two\nlines</p>"
    assert html_to_text(html) == "- Build jobs\n- Ship\n\nTwo lines"


def test_tidy_text_cleans_a_plain_text_field() -> None:
    nbsp = "\N{NO-BREAK SPACE}"
    raw = (
        f"  Charting Every Harbor\n{nbsp}\nWe map{nbsp} routes. \n\n\n\nSecond part.\n"
    )
    assert tidy_text(raw) == "Charting Every Harbor\n\nWe map routes.\n\nSecond part."


def test_tidy_text_keeps_single_line_breaks() -> None:
    assert tidy_text("One\nTwo") == "One\nTwo"


def test_tidy_text_of_blank_input_is_empty() -> None:
    assert tidy_text(" \n\N{NO-BREAK SPACE}\n ") == ""


@pytest.mark.parametrize("image", ["[data:image/png;base64,iVBOR+/w0==]", IMAGE])
def test_embedded_images_are_dropped(image: str) -> None:
    raw = f"A normal week:\n\n{image}\n\nWe also meet in person."
    assert tidy_text(raw) == "A normal week:\n\nWe also meet in person."


def test_brackets_and_text_around_an_embedded_image_are_kept() -> None:
    assert tidy_text(f"See [this {IMAGE} chart]") == "See [this chart]"


def test_talking_about_data_is_not_an_image() -> None:
    text = "You own our data: images, base64 and all [data:image or not]."
    assert tidy_text(text) == text
