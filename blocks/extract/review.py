"""Block 1: show me the extracted job and save it only if I type "y"."""

from pathlib import Path

from core import config, storage
from core.models import Job


def format_job(job: Job) -> str:
    """Turn a Job into readable lines, one field per line."""
    values = job.model_dump()
    values["skills"] = ", ".join(job.skills)
    values["link"] = job.link or "(none)"
    # ljust(12) pads each name with spaces to 12 characters, so the values line up
    return "\n".join(f"{name.ljust(12)}{value}" for name, value in values.items())


def review_and_save(job: Job, path: Path = config.JOBS_FILE) -> bool:
    """Show the job, ask me, and save it only if I type "y" or "yes".

    If the file is open in Excel, ask me to close it and try again.
    Returns True if saved.
    """
    print(format_job(job))
    answer = input('\nSave this job? Type "y" to save, anything else to cancel: ')
    # strip() removes stray spaces; lower() lets "Y" and "YES" count too
    if answer.strip().lower() not in ("y", "yes"):
        print("Cancelled. Nothing was saved.")
        return False

    # Keep trying until the save works or I give up, so a locked file
    # doesn't throw away an extraction that took a while.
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
