"""Models of the Lever Postings API payload (``GET /v0/postings/{site}?mode=json``)."""

from decimal import Decimal

from pydantic import HttpUrl, RootModel

from freshrubric.sources.common import WireModel


class LeverCategories(WireModel):
    """A posting's categories. Every key is optional and varies by board."""

    commitment: str | None = None
    department: str | None = None
    team: str | None = None
    location: str | None = None
    allLocations: tuple[str, ...] = ()  # noqa: N815


class LeverList(WireModel):
    """One titled section of a posting, such as its requirements."""

    text: str = ""
    content: str = ""


class LeverSalaryRange(WireModel):
    """A posting's salary range. The key is absent on boards that don't publish pay."""

    min: Decimal | None = None
    max: Decimal | None = None
    currency: str | None = None
    interval: str | None = None


class LeverPosting(WireModel):
    """One posting. ``createdAt`` is epoch milliseconds."""

    id: str
    text: str
    hostedUrl: HttpUrl  # noqa: N815
    applyUrl: HttpUrl | None = None  # noqa: N815
    createdAt: int | None = None  # noqa: N815
    categories: LeverCategories = LeverCategories()
    workplaceType: str | None = None  # noqa: N815
    description: str = ""
    lists: tuple[LeverList, ...] = ()
    additional: str = ""
    openingPlain: str = ""  # noqa: N815
    salaryRange: LeverSalaryRange | None = None  # noqa: N815


class LeverPostingsPayload(RootModel[tuple[object, ...]]):
    """The top level: a bare array. Postings are validated one at a time."""
