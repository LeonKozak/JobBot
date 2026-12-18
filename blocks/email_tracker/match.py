"""Block 3: decide in plain code which emails the AI needs to see, and for which jobs."""

import re
from pathlib import Path

from blocks.email_tracker.classify import MAX_BODY_CHARACTERS
from blocks.email_tracker.gmail import Email, address_of
from core import config
from core.models import Job
from core.text import contains_word, normalise


def load_job_alert_senders(path: Path = config.JOB_ALERT_SENDERS_FILE) -> list[str]:
    """Read my private skip list. No file means nobody is skipped."""
    if not path.exists():
        return []
    # "utf-8-sig" also accepts the invisible mark some Windows programs put at the start
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    # Keep only what comes before a "#", then drop the lines that are empty
    entries = [line.split("#")[0].strip().lower() for line in lines]
    return [entry for entry in entries if entry]


def is_job_alert(email: Email, senders: list[str]) -> bool:
    """True if the sender is in the skip list (as an exact address or a whole domain)."""
    address = address_of(email.sender)
    domain = address.split("@")[-1]  # the part after the @
    for entry in senders:
        if "@" in entry:
            if address == entry:
                return True
        # A domain also covers its subdomains: "acme.example" covers "e.acme.example".
        # The dot matters: without it, "notacme.example" would count too.
        elif domain == entry or domain.endswith("." + entry):
            return True
    return False


def find_jobs(email: Email, jobs: list[Job]) -> list[Job]:
    """Return the jobs this email may be about.

    Jobs whose company is named win; only if there are none, jobs whose title is named
    count. Left out are rejected jobs (nothing left to update) and jobs added after the
    email arrived (a reply can't come before I applied).
    """
    open_jobs = [
        job for job in jobs
        if job.status != "rejected" and job.date_added <= email.received
    ]
    # The same part of the email that the AI will see
    text = f"{email.sender}\n{email.subject}\n{email.body[:MAX_BODY_CHARACTERS]}"
    by_company = [job for job in open_jobs if _names(text, job.company)]
    return by_company or [job for job in open_jobs if _names(text, _plain_title(job.role))]


def _names(text: str, name: str) -> bool:
    """True if the text has this name as whole words. Never for "unknown" or nothing."""
    return normalise(name) not in ("", "unknown") and contains_word(text, name)


def _plain_title(role: str) -> str:
    """'Data Analyst (m/f/d)' -> 'Data Analyst': emails often leave out that ending."""
    # \( and \) are real brackets; [^()]* is anything between them; $ is the end
    return re.sub(r"\([^()]*\)\s*$", "", role).strip()
