"""The only file that reads and writes the jobs table (an Excel file for now)."""

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter

from core import config
from core.models import Job

# The column headers, in the same order as the Job fields (company, role, ...)
COLUMNS = list(Job.model_fields)
LINK_COLUMN = COLUMNS.index("link") + 1  # Excel counts columns from 1, Python from 0
DATE_COLUMN = COLUMNS.index("date_added") + 1
STATUS_COLUMN = COLUMNS.index("status") + 1

# Row colour for each status (hex colours, like in Excel's "More Colors")
STATUS_COLOURS = {
    "applied": "FFF2CC",  # light yellow
    "interview": "E2EFDA",  # light green
    "rejected": "EDEDED",  # light grey
}
# The rows the colours apply to: every column, from row 2 (below the header) to
# Excel's last row, so rows added later (by the program or by hand) are covered too.
COLOUR_RANGE = f"A2:{get_column_letter(len(COLUMNS))}1048576"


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

    _add_status_colours(sheet)  # also adds them to an older file that lacks them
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


def _status_formula(status: str) -> str:
    """The Excel formula that is true for rows with this status.

    $J2 means: column J (status) is fixed by the $, and the row number 2 shifts for
    each row, so Excel checks every row's own status. Excel's = ignores capitals,
    so "Interview" typed by hand also matches.
    """
    status_letter = get_column_letter(STATUS_COLUMN)
    return f'${status_letter}2="{status}"'


def _add_status_colours(sheet) -> None:
    """Add the conditional formatting that colours each row by its status.

    Excel re-checks these rules whenever a cell changes, so a status I change by
    hand in Excel gets the right colour at once. Rules already in the file are not
    added a second time.
    """
    existing = {
        formula
        for formatting in sheet.conditional_formatting  # each block of rules in the file
        for rule in formatting.rules
        for formula in rule.formula
    }
    for status, colour in STATUS_COLOURS.items():
        formula = _status_formula(status)
        if formula in existing:
            continue
        fill = PatternFill(start_color=colour, end_color=colour, fill_type="solid")
        sheet.conditional_formatting.add(
            COLOUR_RANGE, FormulaRule(formula=[formula], fill=fill)
        )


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
