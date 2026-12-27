"""What a caller sends freshrubric and gets back, as version 1 (ADR-0012b).

``docs/contract/v1`` explains the contract to a caller and holds example answers.
"""

from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)
from pydantic.alias_generators import to_camel

from freshrubric.postings.model import Board, RequiredText, UtcDatetime

VERSION: Final = "1.0"
MOST_POSTINGS: Final = 8
LONGEST_EXCERPT: Final = 800

Level = Literal[
    "entry",
    "mid",
    "senior",
    "staff",
    "principal",
    "manager",
    "senior_manager",
    "director",
    "vp",
    "executive",
]
FailureCode = Literal["bad_request", "unavailable"]
Skill = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class Lookup(BaseModel):
    """A request for postings that match a role.

    A field that isn't listed here is refused, so a caller can't send a job post or
    a person's details by mistake (ADR-0012d).

    Attributes:
        role: The role's title.
        level: How senior the role is, when known.
        skills: Skills the role needs, by name.
        limit: The most postings to return.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    role: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    level: Level | None = None
    skills: Annotated[tuple[Skill, ...], Field(max_length=8)] = ()
    limit: Annotated[int, Field(strict=True, ge=1, le=MOST_POSTINGS)] = 5


class _Answer(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
    )


class PostingExcerpt(_Answer):
    """One real posting, with the part of it a caller may quote.

    Attributes:
        id: The posting's id, which is what a caller cites (ADR-0005b).
        title: The job title.
        company: The company's display name.
        locations: Where the job is. Empty when the board doesn't say.
        board: The job board the posting came from.
        url: The public posting page.
        posted_at: When the posting was first published, in UTC, when known.
        excerpt: A passage copied word for word from the posting.
    """

    id: str
    title: RequiredText
    company: RequiredText
    locations: tuple[str, ...]
    board: Board
    url: HttpUrl
    posted_at: UtcDatetime | None
    excerpt: Annotated[str, Field(min_length=1, max_length=LONGEST_EXCERPT)]

    @model_validator(mode="after")
    def check_id(self) -> Self:
        """Require an id with three parts that starts with the board's name."""
        board, *rest = self.id.split(":")
        if board != self.board or len(rest) != 2 or not all(rest):
            msg = "id must be the board, the company's slug and the board's own id"
            raise ValueError(msg)
        return self


class Found(_Answer):
    """The answer to a lookup. No postings is a normal answer.

    Attributes:
        contract: The version of the contract.
        request_id: Names this answer in freshrubric's logs.
        checked_at: When the job boards were last checked, in UTC.
        postings: The postings that fit, best first.
    """

    contract: Literal["1.0"] = VERSION
    request_id: RequiredText
    checked_at: UtcDatetime
    postings: Annotated[tuple[PostingExcerpt, ...], Field(max_length=MOST_POSTINGS)]


class Failure(_Answer):
    """The body of an answer that went wrong. It never repeats the request.

    A refused key or too many requests has no body to rely on, because Azure answers
    those before freshrubric runs.

    Attributes:
        contract: The version of the contract.
        request_id: Names this answer in freshrubric's logs.
        error: What went wrong, as a word a program can compare.
    """

    contract: Literal["1.0"] = VERSION
    request_id: RequiredText
    error: FailureCode


class Awake(_Answer):
    """The answer to the wake-up call.

    Attributes:
        contract: The version of the contract.
        status: Always ``ok``.
    """

    contract: Literal["1.0"] = VERSION
    status: Literal["ok"] = "ok"
