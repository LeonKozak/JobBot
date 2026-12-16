"""Block 1: show me the extracted job, let me edit it, and save it only if I say yes."""

from pathlib import Path

from pydantic import ValidationError

from core import config, storage
from core.models import Job

FIELDS = list(Job.model_fields)  # every field can be edited, in table order


def format_job(job: Job) -> str:
    """Turn a Job into readable lines, one field per line."""
    values = job.model_dump()
    values["skills"] = ", ".join(job.skills)
    values["link"] = job.link or "(none)"
    # ljust(12) pads each name with spaces to 12 characters, so the values line up
    return "\n".join(f"{name.ljust(12)}{value}" for name, value in values.items())


def edit_field(job: Job) -> Job:
    """Ask which field to change and its new value; return the changed Job.

    If the field doesn't exist or the value isn't allowed, explain and
    return the job unchanged.
    """
    name = input(f"Field to edit ({', '.join(FIELDS)}): ").strip().lower()
    if name not in FIELDS:
        print(f'There is no field called "{name}". Nothing changed.')
        return job

    new_value = input(f"New {name}: ").strip()
    values = job.model_dump()
    if name == "skills":
        values[name] = [s.strip() for s in new_value.split(",") if s.strip()]
    elif name == "link":
        values[name] = new_value or None  # an empty answer removes the link
    else:
        values[name] = new_value

    try:
        return Job(**values)  # builds a new Job, so pydantic checks the new value
    except ValidationError as error:
        # errors() lists what went wrong; "msg" is the readable reason
        print(f"Not a valid {name}: {error.errors()[0]['msg']}. Nothing changed.")
        return job


def review_and_save(job: Job, path: Path = config.JOBS_FILE) -> bool:
    """Show the job and ask me: "y"/"yes" saves, "e" edits a field, anything
    else cancels. After an edit, the fields are shown again before I decide.

    Returns True if saved.
    """
    while True:
        print(format_job(job))
        answer = input(
            '\nSave this job? Type "y" to save, "e" to edit a field, anything else to cancel: '
        )
        # strip() removes stray spaces; lower() lets "Y" and "YES" count too
        answer = answer.strip().lower()
        if answer == "e":
            job = edit_field(job)
            print()
            continue  # back to the top: show the fields again and ask again
        if answer in ("y", "yes"):
            return save_with_retry(job, path)
        print("Cancelled. Nothing was saved.")
        return False


def save_with_retry(job: Job, path: Path) -> bool:
    """Save the job. If the file is open in Excel, ask me to close it and retry.

    Keeps trying until it works or I give up, so a locked file doesn't throw
    away an extraction that took a while. Returns True if saved.
    """
    while True:
        try:
            storage.add_job(job, path)
            print(f"Saved to {path}.")
            return True
        except storage.FileLockedError as error:
            print(error)  # "Close jobs.xlsx in Excel and try again."
            retry = input('Press Enter to try again, or type "c" to cancel: ')
            if retry.strip().lower() == "c":
                print("Cancelled. Nothing was saved.")
                return False
