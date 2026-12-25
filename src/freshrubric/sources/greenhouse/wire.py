"""Models of the Greenhouse Job Board API payload.

As returned with ``content=true&pay_transparency=true``.
"""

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


class GreenhousePayRange(WireModel):
    """One pay range. Amounts are in cents, with no pay period given."""

    min_cents: int | None = None
    max_cents: int | None = None
    currency_type: str | None = None
    title: str | None = None


class GreenhouseJob(WireModel):
    """One job, as listed by ``GET /v1/boards/{token}/jobs``."""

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
    pay_input_ranges: tuple[GreenhousePayRange, ...] | None = None


class GreenhouseJobsPayload(WireModel):
    """The listing's top level. Jobs are validated one at a time by the normalizer."""

    jobs: tuple[object, ...]
