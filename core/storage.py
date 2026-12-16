"""The only file that reads and writes the jobs table (an Excel file for now)."""

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

from core import config
from core.models import Job

# The column headers, in the same order as the Job fields (company, role, ...)
COLUMNS = list(Job.model_fields)
LINK_COLUMN = COLUMNS.index("link") + 1  # Excel counts columns from 1, Python from 0
DATE_COLUMN = COLUMNS.index("date_added") + 1


class FileLockedError(Exception):
    """The Excel file can't be opened or saved, usually because it's open in Excel."""


def add_job(job: Job, path: Path = config.JOBS_FILE) -> None:
    """Add one job as a new row at the bottom of the table."""
    add_jobs([job], path)


def add_jobs(jobs: list[Job], path: Path = config.JOBS_FILE) -> None:
    """Add several jobs as new rows at the bottom of the table, with one save.

    One save means all or nothing: if the file is locked, no row is added.
    Creates the file (with a header row) if it doesn't exist yet.
    """
    if path.exists():
        workbook = _open(path)
    else:
        workbook = Workbook()
        workbook.active.append(COLUMNS)  # header row
    sheet = workbook.active

    for job in jobs:
        values = job.model_dump()  # the Job as a dict: {"company": "Acme", ...}
        values["skills"] = ", ".join(job.skills)  # ["Python", "SQL"] -> "Python, SQL"
        sheet.append([values[column] for column in COLUMNS])

        row = sheet.max_row  # the row we just added
        # A Python date becomes a real Excel date; this sets how Excel shows it.
        sheet.cell(row, DATE_COLUMN).number_format = "yyyy-mm-dd"
        if job.link:
            link_cell = sheet.cell(row, LINK_COLUMN)
            link_cell.hyperlink = job.link  # makes the cell clickable
            link_cell.style = "Hyperlink"  # Excel's blue, underlined link style

    path.parent.mkdir(parents=True, exist_ok=True)  # make the folder if it's missing
    _save(workbook, path)


def list_jobs(path: Path = config.JOBS_FILE) -> list[Job]:
    """Read every row of the table back as a Job. No file yet means no jobs."""
    if not path.exists():
        return []
    sheet = _open(path).active

    jobs = []
    # min_row=2 skips the header row; values_only=True gives plain values, not cells
    for row in sheet.iter_rows(min_row=2, values_only=True):
        values = dict(zip(COLUMNS, row))  # pairs each header with its value
        skills = values["skills"] or ""  # an empty cell is read back as None
        values["skills"] = [s.strip() for s in skills.split(",") if s.strip()]
        if isinstance(values["date_added"], datetime):
            # openpyxl reads Excel dates back as datetime; keep only the date part
            values["date_added"] = values["date_added"].date()
        jobs.append(Job(**values))
    return jobs


def _open(path: Path):
    """Open the workbook, or explain clearly why it can't be opened."""
    try:
        return load_workbook(path)
    except PermissionError:
        raise FileLockedError(f"Close {path.name} in Excel and try again.") from None


def _save(workbook, path: Path) -> None:
    """Save the workbook, or explain clearly why it can't be saved."""
    # Windows locks a file while Excel has it open; saving then gives PermissionError.
    try:
        workbook.save(path)
    except PermissionError:
        # "from None" hides the long technical error, so only our message is shown
        raise FileLockedError(f"Close {path.name} in Excel and try again.") from None
