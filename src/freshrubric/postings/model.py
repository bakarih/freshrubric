"""The common job posting model every board normalizes into (ADR-0005)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

Board = Literal["greenhouse", "lever", "ashby"]
WorkplaceType = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal[
    "full_time", "part_time", "contract", "internship", "temporary"
]
CompensationKind = Literal["salary", "bonus", "equity", "commission", "other"]
CompensationInterval = Literal["year", "month", "week", "day", "hour", "one_time"]

_FROZEN = ConfigDict(frozen=True, extra="forbid")


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


IdPart = Annotated[str, StringConstraints(pattern=r"^[^:\s]+$")]
RequiredText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
OptionalText = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True)] | None,
    BeforeValidator(_blank_to_none),
]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]


def posting_id(board: Board, board_token: str, source_id: str) -> str:
    """Build a posting's namespaced id (ADR-0005b).

    Args:
        board: The job board the posting came from.
        board_token: The board's slug for the company, from the seed list.
        source_id: The board's own id for the posting.

    Returns:
        The id, as ``{board}:{board_token}:{source_id}``.
    """
    return f"{board}:{board_token}:{source_id}"


class CompensationRange(BaseModel):
    """One pay component of a posting, such as a salary band or equity.

    Attributes:
        kind: What is being paid.
        currency: ISO 4217 code, when the board gives one.
        min_amount: Lower bound, when the board gives one.
        max_amount: Upper bound, when the board gives one.
        interval: How often the amount is paid, when known.
        summary: The board's own one-line description, when it has one.
    """

    model_config = _FROZEN

    kind: CompensationKind
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None
    interval: CompensationInterval | None = None
    summary: OptionalText = None

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        """Reject a range whose lower bound is above its upper bound."""
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            msg = "min_amount must not exceed max_amount"
            raise ValueError(msg)
        return self


class JobPosting(BaseModel):
    """A job posting from any board, in one common shape.

    Attributes:
        id: Namespaced id, ``{board}:{board_token}:{source_id}`` (ADR-0005b).
        board: The job board the posting came from.
        board_token: The board's slug for the company.
        source_id: The board's own id for the posting.
        title: The job title.
        company: The company's display name.
        url: The public posting page.
        apply_url: The application page, when the board gives a separate one.
        department: The department, when given.
        team: The team, when given.
        locations: Location names, stripped and deduplicated in order.
        workplace_type: Remote, hybrid or onsite, when the board says.
        employment_type: Full-time, contract and so on, when the board says.
        posted_at: When the posting was first published, in UTC.
        updated_at: When the posting last changed, in UTC, when known.
        description_html: The description as HTML.
        description_text: The description as plain text.
        company_about: The board's "About the company" text, when separate.
        compensation: Pay components, when the board publishes them.
        retrieved_at: When freshrubric fetched the posting, in UTC.
    """

    model_config = _FROZEN

    id: str
    board: Board
    board_token: IdPart
    source_id: IdPart
    title: RequiredText
    company: RequiredText
    url: HttpUrl
    apply_url: HttpUrl | None = None
    department: OptionalText = None
    team: OptionalText = None
    locations: tuple[str, ...] = ()
    workplace_type: WorkplaceType | None = None
    employment_type: EmploymentType | None = None
    posted_at: UtcDatetime | None = None
    updated_at: UtcDatetime | None = None
    description_html: str = ""
    description_text: str = ""
    company_about: OptionalText = None
    compensation: tuple[CompensationRange, ...] = Field(default=())
    retrieved_at: UtcDatetime

    @field_validator("locations")
    @classmethod
    def clean_locations(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        """Strip each location, drop blanks, and drop exact repeats in order."""
        stripped = (location.strip() for location in value)
        return tuple(dict.fromkeys(location for location in stripped if location))

    @model_validator(mode="after")
    def check_id(self) -> Self:
        """Require ``id`` to match ``board``, ``board_token`` and ``source_id``."""
        expected = posting_id(self.board, self.board_token, self.source_id)
        if self.id != expected:
            msg = f"id must be {expected!r}"
            raise ValueError(msg)
        return self


class SkippedPosting(BaseModel):
    """A posting a normalizer couldn't use, and why.

    Attributes:
        source_id: The board's id for the posting, when it could be read.
        reason: What was wrong with it, or why it was left out.
        deliberate: Whether a well-formed posting was left out on purpose, such
            as an unlisted job, rather than being unreadable (ADR-0007b).
    """

    model_config = _FROZEN

    source_id: str | None
    reason: RequiredText
    deliberate: bool = False


class NormalizeResult(BaseModel):
    """What a normalizer returns for one board's payload.

    One malformed posting is skipped and reported here instead of failing
    the whole board (ADR-0005).

    Attributes:
        postings: The postings that normalized cleanly.
        skipped: The postings that didn't, with reasons.
    """

    model_config = _FROZEN

    postings: tuple[JobPosting, ...] = ()
    skipped: tuple[SkippedPosting, ...] = ()
