"""The shared Job model. Every block uses it. One Job = one row in the table."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class JobDetails(BaseModel):
    """The fields the AI fills. Nothing else is shown to the AI."""

    company: str
    role: str
    # No defaults: the model must always fill these (it can still write "unknown").
    # With a default, the schema made them optional and the model skipped them.
    location: str
    country: str
    # Literal means only these exact words are allowed; anything else is rejected
    work_mode: Literal["on-site", "hybrid", "remote", "unknown"]
    seniority: Literal["intern", "junior", "mid", "senior", "unknown"]
    skills: list[str]


class Job(JobDetails):
    """A full row: the AI's fields (inherited from JobDetails) plus the ones below,
    which are filled by the program or by me, never by the AI."""

    link: str | None = None  # the URL I paste, if any
    # default_factory calls date.today() each time a Job is made, so the date is
    # always today, not the day the program started
    date_added: date = Field(default_factory=date.today)
    status: Literal["applied", "interview", "rejected"] = "applied"
