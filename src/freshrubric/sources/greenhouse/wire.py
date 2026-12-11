"""Models of the Greenhouse Job Board API payload, as returned with ``content=true``."""

from pydantic import AwareDatetime, HttpUrl

from freshrubric.sources.common import WireModel


class GreenhouseLocation(WireModel):
    """A job's free-text location."""

    name: str | None = None


class GreenhouseDepartment(WireModel):
    """One department a job belongs to."""

    name: str


class GreenhouseOffice(WireModel):
    """One office a job is listed under. Offices form a hierarchy."""

    location: str | None = None


class GreenhouseJob(WireModel):
    """One job, as listed by ``GET /v1/boards/{token}/jobs?content=true``."""

    id: int
    title: str
    company_name: str | None = None
    absolute_url: HttpUrl
    location: GreenhouseLocation | None = None
    departments: tuple[GreenhouseDepartment, ...] = ()
    offices: tuple[GreenhouseOffice, ...] = ()
    first_published: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    content: str = ""


class GreenhouseJobsPayload(WireModel):
    """The listing's top level. Jobs are validated one at a time by the normalizer."""

    jobs: tuple[object, ...]
