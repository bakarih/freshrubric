"""The roles that the eval tries (ADR-0011f)."""

import tomllib
from importlib.resources import files
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

type _Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class Role(BaseModel):
    """A role to write a job description for.

    Attributes:
        role: What to ask for.
        fits: A source fits if its title has any of these, whatever the case.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    role: _Text
    fits: Annotated[tuple[_Text, ...], Field(min_length=1)]


class _RoleList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    roles: Annotated[tuple[Role, ...], Field(min_length=1)]


def parse_roles(text: str) -> tuple[Role, ...]:
    """Parse and check a list of roles.

    Args:
        text: The list as TOML, with one ``[[roles]]`` table per role.

    Returns:
        The roles, in file order.

    Raises:
        tomllib.TOMLDecodeError: If the text isn't TOML.
        pydantic.ValidationError: If the list is empty or an entry is malformed.
    """
    return _RoleList.model_validate(tomllib.loads(text)).roles


def load_roles() -> tuple[Role, ...]:
    """Load the list that ships with freshrubric."""
    path = files("freshrubric.evals").joinpath("roles.toml")
    return parse_roles(path.read_text(encoding="utf-8"))
