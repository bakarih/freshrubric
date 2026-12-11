"""Models of the Ashby job board payload, fetched with ``includeCompensation=true``."""

from decimal import Decimal

from pydantic import AwareDatetime, HttpUrl

from freshrubric.sources.common import WireModel


class AshbySecondaryLocation(WireModel):
    """One extra location a job is open in."""

    location: str | None = None


class AshbyCompensationComponent(WireModel):
    """One pay component. ``currencyCode`` is absent on some components."""

    compensationType: str | None = None  # noqa: N815
    interval: str | None = None
    currencyCode: str | None = None  # noqa: N815
    minValue: Decimal | None = None  # noqa: N815
    maxValue: Decimal | None = None  # noqa: N815


class AshbyCompensation(WireModel):
    """A job's compensation. Present but empty when the board publishes no pay."""

    summaryComponents: tuple[AshbyCompensationComponent, ...] = ()  # noqa: N815


class AshbyJob(WireModel):
    """One job. ``isRemote`` is not modeled: it is true on hybrid jobs."""

    id: str
    title: str
    department: str | None = None
    team: str | None = None
    employmentType: str | None = None  # noqa: N815
    location: str | None = None
    secondaryLocations: tuple[AshbySecondaryLocation, ...] = ()  # noqa: N815
    workplaceType: str | None = None  # noqa: N815
    isListed: bool = True  # noqa: N815
    publishedAt: AwareDatetime | None = None  # noqa: N815
    jobUrl: HttpUrl  # noqa: N815
    applyUrl: HttpUrl | None = None  # noqa: N815
    descriptionHtml: str = ""  # noqa: N815
    descriptionPlain: str = ""  # noqa: N815
    shouldDisplayCompensationOnJobPostings: bool = True  # noqa: N815
    compensation: AshbyCompensation = AshbyCompensation()


class AshbyJobBoardPayload(WireModel):
    """The top level. Jobs are validated one at a time by the normalizer."""

    jobs: tuple[object, ...]
