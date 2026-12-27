"""The companies whose job boards freshrubric fetches (ADR-0006c)."""

import tomllib
from importlib.resources import files
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from freshrubric.postings import Board


class Seed(BaseModel):
    """One company's job board.

    Attributes:
        board: The job board provider.
        board_token: The company's name in the provider's URLs. Limited to
            characters that can't change the URL it's placed in.
        company: The company's display name.
        left_out: Whether to stop fetching the company, take its postings out of
            search and delete what was saved from its board (ADR-0007h).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    board: Board
    board_token: Annotated[
        str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    ]
    company: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    left_out: bool = False


class _SeedList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    seeds: Annotated[tuple[Seed, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def check_no_repeats(self) -> Self:
        """Reject a board listed twice, ignoring case."""
        seen: set[tuple[Board, str]] = set()
        for seed in self.seeds:
            key = (seed.board, seed.board_token.casefold())
            if key in seen:
                msg = f"{seed.board}/{seed.board_token} is listed twice"
                raise ValueError(msg)
            seen.add(key)
        return self


def parse_seeds(text: str) -> tuple[Seed, ...]:
    """Parse and check a seed list.

    Args:
        text: The list as TOML, with one ``[[seeds]]`` table per company.

    Returns:
        The seeds, in file order.

    Raises:
        tomllib.TOMLDecodeError: If the text isn't TOML.
        pydantic.ValidationError: If the list is empty, an entry is malformed,
            or a board is listed twice.
    """
    return _SeedList.model_validate(tomllib.loads(text)).seeds


def load_seeds() -> tuple[Seed, ...]:
    """Load the checked-in seed list, ``seeds.toml``.

    Returns:
        The seeds, in file order.
    """
    return parse_seeds(files("freshrubric").joinpath("seeds.toml").read_text("utf-8"))
