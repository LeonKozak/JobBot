"""Block 3: remember which emails were already checked, so I'm never asked twice.

The file holds only Gmail's message ID, the result and the date, never email text.
"""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from core import config

# What happened to an email:
# - updated: I said "y" and the job's status was saved
# - declined: I said "n"
# - unchanged: the job already had that status
# - confirmation / other: the AI's category; the status doesn't change
Result = Literal["updated", "declined", "unchanged", "confirmation", "other"]


class CheckedEmail(BaseModel):
    """One email that doesn't need checking again."""

    result: Result
    checked_on: date = Field(default_factory=date.today)  # today, worked out each time


class CheckedEmails(BaseModel):
    """Everything in the file."""

    # False until one run has finished completely. Until then, the search keeps going
    # back to my first applications, so quitting halfway doesn't lose older emails.
    first_run_done: bool = False
    emails: dict[str, CheckedEmail] = {}  # {Gmail message ID: what happened}


def load(path: Path = config.CHECKED_EMAILS_FILE) -> CheckedEmails:
    """Read the file. No file yet means nothing was checked.

    A damaged file raises ValidationError instead of silently starting again.
    """
    if not path.exists():
        return CheckedEmails()
    return CheckedEmails.model_validate_json(path.read_text(encoding="utf-8"))


def remember(
    checked: CheckedEmails,
    message_id: str,
    result: Result,
    path: Path = config.CHECKED_EMAILS_FILE,
) -> None:
    """Add one email and save at once, so quitting later doesn't lose it."""
    checked.emails[message_id] = CheckedEmail(result=result)
    _save(checked, path)


def finish_first_run(
    checked: CheckedEmails, path: Path = config.CHECKED_EMAILS_FILE
) -> None:
    """Note that one run finished completely; later runs can search fewer days."""
    checked.first_run_done = True
    _save(checked, path)


def _save(checked: CheckedEmails, path: Path) -> None:
    """Write the whole file again."""
    path.parent.mkdir(parents=True, exist_ok=True)  # make the folder if it's missing
    # Write a second file first, then swap it in. If the program stops while writing,
    # the old file is still complete.
    temporary = path.with_suffix(".tmp")
    temporary.write_text(checked.model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(path)
