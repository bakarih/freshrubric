"""Turn posting HTML into readable plain text, using only the standard library."""

import re
from html.parser import HTMLParser
from typing import override

_BLOCK_TAGS = frozenset(
    {
        "article",
        "blockquote",
        "div",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tr",
        "ul",
    }
)
_PARAGRAPH_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6", "p"})
_SKIPPED_TAGS = frozenset({"script", "style"})
_INLINE_SPACE = re.compile(r"[^\S\n]+")
_SOURCE_WHITESPACE = re.compile(r"\s+")
_BLANK_RUNS = re.compile(r"\n{3,}")
_IMAGE = r"data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]*"
_EMBEDDED_IMAGE = re.compile(rf"\[{_IMAGE}\]|{_IMAGE}")


class _TextCollector(HTMLParser):
    """Collects text, turning block structure into line breaks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED_TAGS:
            self._skip_depth += 1
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in _PARAGRAPH_TAGS:
            self.parts.append("\n\n")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in _PARAGRAPH_TAGS:
            self.parts.append("\n\n")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    @override
    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            # Newlines in the markup are just whitespace in HTML.
            self.parts.append(_SOURCE_WHITESPACE.sub(" ", data))


def tidy_text(text: str) -> str:
    """Tidy plain text from a board or from converted HTML.

    Runs of spaces (non-breaking ones included) collapse to one, each line is
    stripped, and runs of blank lines collapse to a single blank line. Images
    embedded in the text are dropped: some boards include them, and one can be
    hundreds of times longer than the words around it.

    Args:
        text: The plain text to tidy.

    Returns:
        The tidied text, with no leading or trailing whitespace.
    """
    text = _EMBEDDED_IMAGE.sub("", text)
    lines = (_INLINE_SPACE.sub(" ", line).strip() for line in text.split("\n"))
    return _BLANK_RUNS.sub("\n\n", "\n".join(lines)).strip()


def html_to_text(html: str) -> str:
    """Convert posting HTML to plain text.

    Paragraphs and headings are separated by a blank line, line breaks and
    other block elements start a new line, and list items get a ``- `` bullet.
    Entities are decoded, script and style content is dropped, and runs of
    spaces collapse to one.

    Args:
        html: The HTML to convert. Already-unescaped markup, not entity-encoded.

    Returns:
        The plain text, with no leading or trailing whitespace.
    """
    collector = _TextCollector()
    collector.feed(html)
    collector.close()
    return tidy_text("".join(collector.parts))
