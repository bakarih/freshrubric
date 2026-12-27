"""Try the hosted lookup's rules on the real index (ADR-0012h).

Run it with ``python -m freshrubric.evals.lookups``. It needs ``az login`` and
``AZURE_SEARCH_URL``, and costs well under a cent.
"""

import os
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.resources import files
from typing import Annotated

from azure.identity import AzureCliCredential
from pydantic import BaseModel, ConfigDict, Field

from freshrubric.contract import Lookup
from freshrubric.retrieve.lookup import look_up
from freshrubric.search.clients import sign_in
from freshrubric.search.definitions import NAME as INDEX_NAME
from freshrubric.search.errors import SearchError
from freshrubric.search.query import PostingsService


class Expected(BaseModel):
    """A role to look up.

    Attributes:
        role: What to ask for.
        finds: Whether any posting should fit it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    role: str
    finds: bool


class _List(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lookups: Annotated[tuple[Expected, ...], Field(min_length=1)]


@dataclass(frozen=True)
class Found:
    """What one lookup returned.

    Attributes:
        expected: The role, and whether it should find anything.
        titles: The title and company of each posting, best first.
    """

    expected: Expected
    titles: tuple[str, ...]

    @property
    def right(self) -> bool:
        """Whether it found something exactly when it should."""
        return bool(self.titles) == self.expected.finds


def load_expected() -> tuple[Expected, ...]:
    """Load the list that ships with freshrubric."""
    text = files("freshrubric.evals").joinpath("lookups.toml").read_text("utf-8")
    return _List.model_validate(tomllib.loads(text)).lookups


def try_all(
    expected: Iterable[Expected], postings: PostingsService
) -> tuple[Found, ...]:
    """Look every role up.

    Args:
        expected: The roles.
        postings: The index to search.

    Returns:
        What each lookup returned, in order.

    Raises:
        SearchError: If the search service refuses or can't be reached.
    """
    return tuple(
        Found(
            role,
            tuple(
                f"{posting.title} at {posting.company}"
                for posting in look_up(postings, Lookup(role=role.role, level="mid"))
            ),
        )
        for role in expected
    )


def main() -> int:
    """Print what each role finds, for a person to read.

    Returns:
        0 if every role found something exactly when it should, and 1 otherwise.
    """
    url = os.environ.get("AZURE_SEARCH_URL", "")
    if not url:
        print("Set AZURE_SEARCH_URL first (see infra/README.md)", file=sys.stderr)
        return 2
    try:
        clients = sign_in(url, AzureCliCredential())
        results = try_all(
            load_expected(), clients.indexes.get_search_client(INDEX_NAME)
        )
    except SearchError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    for result in results:
        print(f"{'  ' if result.right else '! '}{result.expected.role}")
        for title in result.titles or ("nothing",):
            print(f"      {title}")
    wrong = sum(not result.right for result in results)
    print(f"\n{len(results) - wrong} of {len(results)} as expected")
    return 1 if wrong else 0


if __name__ == "__main__":  # pragma: no cover - the line that starts it by hand
    sys.exit(main())
