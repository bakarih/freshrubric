"""Decide whether a posting is for the same job as a role (ADR-0012h).

The search service always returns its nearest matches, even when nothing is close.
These rules compare titles, so a role that no company is hiring for gets nothing.
"""

import re
from itertools import pairwise
from typing import Final

from freshrubric.contract import Level

_SAME: Final = (
    (r"\bml\b", "machine learning"),
    (r"\bcsm\b", "customer success manager"),
    (r"\bsdr\b", "sales development representative"),
    (r"\bbdr\b", "business development representative"),
    (r"\bsre\b", "site reliability engineer"),
    (r"\bswe\b", "software engineer"),
    (r"\bfull[\s-]+stack\b", "fullstack"),
    (r"\bfront[\s-]+end\b", "frontend"),
    (r"\bback[\s-]+end\b", "backend"),
    (r"\bchief of staff\b", "chiefofstaff"),
    (r"\bvice president\b", "vp"),
    (r"\binternship\b", "intern"),
)
_SAME_WORD: Final = {
    "developer": "engineer",
    "programmer": "engineer",
    "head": "manager",
    "director": "manager",
    "vp": "manager",
}
_WORD: Final = re.compile(r"[\w+#&]+")
# What comes after one of these narrows a title: "Account Executive, Healthcare".
_ASIDE: Final = re.compile(r"[,(/|:\u2013\u2014]|\s-\s")
_FILLER: Final = frozenset({"of", "the", "and", "for", "to", "a", "an", "in", "&"})
_LEVELS: Final = frozenset(
    {
        *("senior", "sr", "junior", "jr", "staff", "principal", "associate", "entry"),
        *("mid", "level", "i", "ii", "iii", "iv", "1", "2", "3", "4"),
    }
)
# Common in titles, but they rarely change what the job is.
_EXTRAS: Final = frozenset(
    {"software", "enterprise", "commercial", "strategic", "global", "regional"}
    | {"remote", "hybrid"}
)
_IGNORED: Final = _LEVELS | _EXTRAS | _FILLER
# Too broad to stand for a job alone.
_BROAD: Final = frozenset(
    {"engineer", "manager", "specialist", "analyst", "representative"}
    | {"coordinator", "consultant", "architect", "designer", "administrator"}
    | {"assistant"}
)


def fits(role: str, title: str) -> bool:
    """Tell whether a posting's title is for the same job as a role.

    The role's main words have to stand together in the title, in any order. They can
    go past a comma or a dash only if nothing else follows it there: "Manager,
    Engineering" is an engineering manager, but "Director, Product Design" isn't a
    product manager. Level words don't count, so a senior role fits a junior posting.
    An internship only fits a role that is one.

    Args:
        role: The role a caller asked about.
        title: The posting's title.

    Returns:
        Whether the posting fits.
    """
    needed = frozenset(_main_words(role))
    if not needed or ("intern" in _words(title) and "intern" not in needed):
        return False
    parts = [
        [w for w in _words(part) if w in needed or w not in _IGNORED]
        for part in _ASIDE.split(title)
    ]
    return any(_together(needed, part, after) for part, after in pairwise([*parts, []]))


def _together(needed: frozenset[str], part: list[str], after: list[str]) -> bool:
    """Look for the words in one part, or in its end and all of the part after it."""
    size = len(needed)
    runs = [part[start : start + size] for start in range(len(part) - size + 1)]
    left = size - len(after)
    if 0 < left <= len(part):
        runs.append(part[-left:] + after)
    return any(needed == frozenset(run) for run in runs)


def seniority(title: str) -> Level:
    """Read how senior a job is from its title.

    Args:
        title: The posting's title.

    Returns:
        The level, or ``mid`` when the title doesn't say.
    """
    words = frozenset(_WORD.findall(_spelled_out(title)))
    if words & {"junior", "jr", "intern", "entry", "associate"}:
        return "entry"
    if "chief" in words:
        return "executive"
    if "vp" in words:
        return "vp"
    if words & {"director", "head"}:
        return "director"
    senior = bool(words & {"senior", "sr"})
    if "manager" in words:
        return "senior_manager" if senior else "manager"
    if "principal" in words:
        return "principal"
    if "staff" in words:
        return "staff"
    return "senior" if senior else "mid"


def _main_words(role: str) -> list[str]:
    """Keep the words that say what the job is, as few as still say it."""
    main = _words(_ASIDE.split(role.strip(), maxsplit=1)[0])
    if not frozenset(main) - _BROAD - _LEVELS - _FILLER:
        main = _words(role)
    named = [word for word in main if word not in _LEVELS | _FILLER] or main
    core = [word for word in named if word not in _EXTRAS]
    return core if frozenset(core) - _BROAD else named


def _words(title: str) -> list[str]:
    words = _WORD.findall(_spelled_out(title))
    # "Lead" is a job at the end of a title, and a level anywhere else.
    if words and words[-1] == "lead":
        words[-1] = "manager"
    return [_plain(word) for word in words if word != "lead"]


def _plain(word: str) -> str:
    single = (
        word[:-1] if len(word) > 3 and word[-1] == "s" and word[-2] != "s" else word
    )
    return _SAME_WORD.get(single, single)


def _spelled_out(title: str) -> str:
    text = title.casefold()
    for pattern, full in _SAME:
        text = re.sub(pattern, full, text)
    return text
