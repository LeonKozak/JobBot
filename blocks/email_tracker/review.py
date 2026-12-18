"""Block 3: show me one email and change a job's status only if I say yes."""

from pathlib import Path

from blocks.email_tracker.checked import Result
from blocks.email_tracker.classify import Kind
from blocks.email_tracker.gmail import Email
from core import config, storage
from core.models import Job
from core.text import printable

# The status each kind of email leads to; the other kinds don't change anything
NEW_STATUS = {"rejection": "rejected", "interview": "interview"}


class Quit(Exception):
    """I typed "q": stop checking emails for now."""


def review_email(
    email: Email, kind: Kind, jobs: list[Job], path: Path = config.JOBS_FILE
) -> Result | None:
    """Show the email and, for a rejection or interview, ask me before any change.

    Returns the result to remember, or None if the email should come back next time.
    """
    print(f"\n[{kind}] {email.received}  {printable(email.sender)}")
    print(f"  {printable(email.subject)}")
    if kind not in NEW_STATUS:
        return kind

    new_status = NEW_STATUS[kind]
    jobs = [job for job in jobs if job.status != new_status]
    if not jobs:
        print(f'  Already "{new_status}". Nothing to change.')
        return "unchanged"

    job = _choose_job(jobs)
    if job is None:
        return "declined"
    question = f"  {_describe(job)}: {job.status} -> {new_status}? (y/n, q to quit) "
    while True:
        answer = _ask(question)
        if answer in ("y", "yes"):
            return _update(job, new_status, path)
        if answer in ("n", "no"):
            return "declined"
        # Anything else is probably a typo. "n" is remembered for good, so ask again.


def _ask(question: str) -> str:
    """Ask me something; "q" stops everything."""
    answer = input(question).strip().lower()
    if answer == "q":
        raise Quit
    return answer


def _describe(job: Job) -> str:
    return f"{job.company}, {job.role}"


def _choose_job(jobs: list[Job]) -> Job | None:
    """Return the only job, or the one I pick from a list. None means none of them."""
    if len(jobs) == 1:
        return jobs[0]
    print("  Which job is this about?")
    for number, job in enumerate(jobs, start=1):
        print(f"  {number}. {_describe(job)} ({job.status}, added {job.date_added})")
    while True:
        answer = _ask('  Number, or "n" for none of them (q to quit): ')
        if answer in ("n", "no"):
            return None
        # isdecimal() is true only for digits, so int() can't fail
        if answer.isdecimal() and 1 <= int(answer) <= len(jobs):
            return jobs[int(answer) - 1]


def _update(job: Job, new_status: str, path: Path) -> Result | None:
    """Save the new status. If Excel has the file open, let me close it and retry."""
    while True:
        try:
            storage.update_status(job, new_status, path)
            print("  Saved.")
            return "updated"
        except storage.FileLockedError as error:
            print(f"  {error}")  # "Close jobs.xlsx in Excel and try again."
            if _ask('  Press Enter to try again, or "c" to skip this email: ') == "c":
                return None
        except storage.JobNotFoundError as error:
            print(f"  {error}")
            return None
