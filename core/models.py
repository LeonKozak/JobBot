"""The shared Job model. Every block uses it. One Job = one row in the table."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Job(BaseModel):
    # Filled by the AI
    company: str
    role: str
    location: str = "unknown"  # as written in the ad
    country: str = "unknown"
    # Literal means only these exact words are allowed; anything else is rejected
    work_mode: Literal["on-site", "hybrid", "remote", "unknown"]
    seniority: Literal["intern", "junior", "mid", "senior", "unknown"]
    skills: list[str]

    # Filled by the program or by me, never by the AI
    link: str | None = None  # the URL I paste, if any
    # default_factory calls date.today() each time a Job is made, so the date is
    # always today, not the day the program started
    date_added: date = Field(default_factory=date.today)
    status: Literal[
        "applied", "assessment", "interview", "offer", "rejected", "withdrawn"
    ] = "applied"
