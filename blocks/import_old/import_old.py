"""Step 8: one-time import of my old Applications.xlsx into jobs.xlsx. No AI."""

import warnings
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from core import config, storage
from core.models import Job

# Old column header -> what the importer needs it for. Salary is not listed, so it's skipped.
ROLE = "Job Title"
LINK = "Job Link"
COMPANY = "Company Name"
WORK_MODE = "Hybrid / Remote"
LOCATION = "Location"
DATE = "Date Applied"
STATUS = "Status"


def read_old_jobs(path: Path) -> tuple[list[Job], list[str]]:
    """Read the old sheet and turn each row into a Job.

    Returns the jobs and a list of notes about cells that were empty and got "unknown".
    """
    with warnings.catch_warnings():
        # openpyxl warns that it can't read the sheet's dropdown lists; harmless here
        warnings.simplefilter("ignore")
        sheet = load_workbook(path).worksheets[0]  # the first sheet (Sheet1)

    # Find each column by its header name, so the column order doesn't matter.
    # strip() because old headers or values may have stray spaces (like "Applied ").
    columns = {str(cell.value).strip(): index for index, cell in enumerate(sheet[1])}

    jobs = []
    notes = []
    # enumerate(..., start=2) counts rows like Excel does: the header is row 1
    for row_number, row in enumerate(sheet.iter_rows(min_row=2), start=2):
        if all(cell.value is None for cell in row):
            continue  # skip completely empty rows

        def text(header):
            """The cell's text without stray spaces, or "" if the cell is empty."""
            value = row[columns[header]].value
            return str(value).strip() if value is not None else ""

        company = text(COMPANY)
        role = text(ROLE)
        if not company:
            company = "unknown"
            notes.append(f"row {row_number}: no {COMPANY}, set to \"unknown\"")
        if not role:
            role = "unknown"
            notes.append(f"row {row_number}: no {ROLE}, set to \"unknown\"")

        # The real URL is in the cell's hyperlink, not in the text it shows
        link_cell = row[columns[LINK]]
        link = link_cell.hyperlink.target if link_cell.hyperlink else None

        date_added = row[columns[DATE]].value
        if isinstance(date_added, datetime):
            date_added = date_added.date()  # keep only the date part

        jobs.append(
            Job(
                company=company,
                role=role,
                location=text(LOCATION) or "unknown",
                country="unknown",
                work_mode=text(WORK_MODE).lower() or "unknown",  # "Hybrid" -> "hybrid"
                seniority="unknown",
                skills=[],
                link=link,
                date_added=date_added,
                status=text(STATUS).lower(),  # "Applied " -> "applied"
            )
        )
    return jobs, notes


def summarize(jobs: list[Job], notes: list[str]) -> str:
    """A short summary of what would be imported, for me to check before saving."""

    def counts(values):
        # Counter counts how often each value appears: {"hybrid": 37, "remote": 15, ...}
        return ", ".join(f"{value} {n}" for value, n in Counter(values).most_common())

    dates = [job.date_added for job in jobs]
    lines = [
        f"Found {len(jobs)} jobs to import.",
        f"  status:     {counts(job.status for job in jobs)}",
        f"  work_mode:  {counts(job.work_mode for job in jobs)}",
        f"  with link:  {sum(1 for job in jobs if job.link)} of {len(jobs)}",
        f"  dates:      {min(dates)} to {max(dates)}" if dates else "  dates:      (none)",
        "  country and seniority will be \"unknown\", skills empty; Salary is skipped.",
    ]
    if notes:
        lines.append('Empty cells filled with "unknown":')
        lines += [f"  {note}" for note in notes]
    return "\n".join(lines)


def import_old(
    old_path: Path = config.OLD_APPLICATIONS_FILE, jobs_path: Path = config.JOBS_FILE
) -> bool:
    """Show a summary of the old jobs and save them all only if I type "y" or "yes".

    Refuses to run if jobs.xlsx already has jobs, so I can't import twice by accident.
    Returns True if saved.
    """
    already_saved = len(storage.list_jobs(jobs_path))
    if already_saved:
        print(
            f"{jobs_path.name} already has {already_saved} jobs, so the import won't run "
            "(it would add the old jobs a second time). Nothing was saved."
        )
        return False

    jobs, notes = read_old_jobs(old_path)
    print(summarize(jobs, notes))

    answer = input('\nImport these jobs? Type "y" to save, anything else to cancel: ')
    if answer.strip().lower() not in ("y", "yes"):
        print("Cancelled. Nothing was saved.")
        return False
    try:
        storage.add_jobs(jobs, jobs_path)  # one save: all jobs or none
    except storage.FileLockedError as error:
        print(f"{error} Nothing was saved.")
        return False
    print(f"Imported {len(jobs)} jobs into {jobs_path}.")
    return True
