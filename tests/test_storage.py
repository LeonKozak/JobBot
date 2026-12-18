from datetime import date

import pytest
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError

from core import storage
from core.models import Job


def make_job(**changes):
    """A made-up job; pass changes to override any field."""
    fields = {
        "company": "Acme",
        "role": "Data Analyst",
        "location": "Berlin",
        "country": "Germany",
        "work_mode": "hybrid",
        "seniority": "junior",
        "skills": ["Python", "SQL"],
        "link": "https://example.com/jobs/1",
        "date_added": date(2026, 12, 16),
    }
    fields.update(changes)
    return Job(**fields)


# tmp_path is a pytest fixture: a new empty folder for each test, deleted afterwards.
# So no test ever touches data/jobs.xlsx.


def test_list_jobs_with_no_file_is_empty(tmp_path):
    assert storage.list_jobs(tmp_path / "jobs.xlsx") == []


def test_add_then_list_gives_the_same_jobs(tmp_path):
    path = tmp_path / "jobs.xlsx"
    first = make_job()
    second = make_job(company="Globex", link=None, skills=[], status="interview")

    storage.add_job(first, path)
    storage.add_job(second, path)

    assert storage.list_jobs(path) == [first, second]


def test_add_jobs_adds_many_with_one_save(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(company="First"), path)
    jobs = [make_job(company="Second"), make_job(company="Third", link=None)]

    saves = []
    real_save = Workbook.save

    def counting_save(self, filename):
        saves.append(1)
        real_save(self, filename)

    monkeypatch.setattr(Workbook, "save", counting_save)

    storage.add_jobs(jobs, path)

    assert len(saves) == 1
    assert [job.company for job in storage.list_jobs(path)] == ["First", "Second", "Third"]


def test_add_jobs_on_a_locked_file_adds_nothing(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    def locked_save(self, filename):
        raise PermissionError("file is locked")

    monkeypatch.setattr(Workbook, "save", locked_save)

    with pytest.raises(storage.FileLockedError):
        storage.add_jobs([make_job(company="New")] * 3, path)
    assert len(storage.list_jobs(path)) == 1  # still only the first job


def test_new_file_has_a_header_and_skills_as_text(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    sheet = load_workbook(path).active
    assert [cell.value for cell in sheet[1]] == [
        "Company", "Role", "Location", "Country", "Work mode",
        "Seniority", "Skills", "Link", "Date added", "Status",
    ]
    skills_column = storage.COLUMNS.index("skills") + 1
    assert sheet.cell(2, skills_column).value == "Python, SQL"


def test_date_is_a_real_excel_date(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    cell = load_workbook(path).active.cell(2, storage.DATE_COLUMN)
    assert cell.is_date  # Excel sees a date, not text
    assert cell.number_format == "yyyy-mm-dd"


def test_link_is_clickable(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    cell = load_workbook(path).active.cell(2, storage.LINK_COLUMN)
    assert cell.hyperlink.target == "https://example.com/jobs/1"


def test_locked_file_gives_a_clear_message(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"

    def locked_save(self, filename):
        raise PermissionError("file is locked")  # what Windows does when Excel has it open

    monkeypatch.setattr(Workbook, "save", locked_save)

    with pytest.raises(storage.FileLockedError, match="Close jobs.xlsx in Excel"):
        storage.add_job(make_job(), path)


def status_rules(path):
    """Read back the colour rules in the file: {formula: colour}."""
    sheet = load_workbook(path).active
    rules = {}
    for formatting in sheet.conditional_formatting:
        for rule in formatting.rules:
            # Excel stores colours with 2 extra letters in front (e.g. "00FFF2CC")
            rules[rule.formula[0]] = rule.dxf.fill.fgColor.rgb[-6:]
            assert str(formatting.sqref) == storage.COLOUR_RANGE  # the whole rows
    return rules


def test_new_file_gets_status_colours(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    assert status_rules(path) == {
        '$J2="applied"': "FFF2CC",  # light yellow
        '$J2="interview"': "E2EFDA",  # light green
        '$J2="rejected"': "EDEDED",  # light grey
    }


def test_status_column_is_j():
    # The formulas say $J; this fails if a new field ever moves the status column
    assert storage.COLUMNS[9] == "status"


def test_colours_are_added_to_an_existing_file_without_them(tmp_path):
    path = tmp_path / "jobs.xlsx"
    old = Workbook()  # a file made before colour coding existed
    old.active.append(storage.COLUMNS)
    old.save(path)
    assert status_rules(path) == {}

    storage.add_job(make_job(), path)

    assert len(status_rules(path)) == 3


def test_colours_are_not_added_twice(tmp_path):
    path = tmp_path / "jobs.xlsx"
    for _ in range(3):  # _ means "I don't need the loop number"
        storage.add_job(make_job(), path)

    sheet = load_workbook(path).active
    rule_count = sum(len(formatting.rules) for formatting in sheet.conditional_formatting)
    assert rule_count == 3


def test_headers_cover_every_field_in_order():
    assert list(storage.HEADERS) == storage.COLUMNS


def test_header_is_bold_frozen_and_filtered(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_jobs([make_job(), make_job(company="Globex")], path)

    sheet = load_workbook(path).active
    assert all(cell.font.bold for cell in sheet[1])
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref == "A1:J3"  # header + 2 jobs


def test_filter_grows_with_new_rows(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)
    storage.add_job(make_job(), path)

    assert load_workbook(path).active.auto_filter.ref == "A1:J3"


def test_columns_are_wide_enough(tmp_path):
    path = tmp_path / "jobs.xlsx"
    long_link = "https://example.com/" + "x" * 200
    storage.add_job(make_job(company="A Very Long Company Name GmbH", link=long_link), path)

    widths = load_workbook(path).active.column_dimensions
    assert widths["A"].width >= len("A Very Long Company Name GmbH")
    assert widths["I"].width >= len("2026-12-16")  # the date, so no more ########
    assert widths["I"].width >= len("Date added")  # and its header
    assert widths["H"].width == storage.MAX_WIDTH  # a long link is capped


def test_old_file_gets_new_header_and_widths_and_still_reads(tmp_path):
    path = tmp_path / "jobs.xlsx"
    old = Workbook()  # a file made before this change: field names as headers
    old.active.append(storage.COLUMNS)
    old.save(path)
    storage.add_job(make_job(company="First"), path)

    sheet = load_workbook(path).active
    assert sheet["A1"].value == "Company"
    assert sheet["I1"].value == "Date added"
    assert sheet.column_dimensions["I"].width >= 10
    assert [job.company for job in storage.list_jobs(path)] == ["First"]


def set_cell(path, row, field, value):
    """Change one cell, like I would by hand in Excel."""
    workbook = load_workbook(path)
    workbook.active.cell(row, storage.COLUMNS.index(field) + 1).value = value
    workbook.save(path)


def test_list_jobs_accepts_capitals_typed_by_hand(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)
    set_cell(path, 2, "status", "Interview ")
    set_cell(path, 2, "work_mode", "Hybrid")
    set_cell(path, 2, "seniority", "JUNIOR")

    assert storage.list_jobs(path) == [make_job(status="interview")]


def test_list_jobs_still_rejects_an_unknown_status(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)
    set_cell(path, 2, "status", "maybe")

    with pytest.raises(ValidationError):
        storage.list_jobs(path)


def test_empty_rows_are_skipped_and_the_right_row_is_updated(tmp_path):
    path = tmp_path / "jobs.xlsx"
    # No links here: openpyxl refills an emptied cell from its leftover hyperlink, while
    # Excel removes the hyperlink too, so a link would make this test unlike real use
    first = make_job(company="First", link=None)
    cleared = make_job(company="Cleared", link=None)
    second = make_job(company="Second", link=None)
    storage.add_jobs([first, cleared, second], path)
    for field in storage.COLUMNS:
        set_cell(path, 3, field, None)

    assert storage.list_jobs(path) == [first, second]
    storage.update_status(second, "rejected", path)

    sheet = load_workbook(path).active
    assert sheet.cell(4, storage.STATUS_COLUMN).value == "rejected"
    assert sheet.cell(3, storage.STATUS_COLUMN).value is None


def test_update_status_changes_only_that_job(tmp_path):
    path = tmp_path / "jobs.xlsx"
    analyst = make_job()
    engineer = make_job(role="Data Engineer")  # same company, another role
    storage.add_jobs([analyst, engineer], path)

    storage.update_status(engineer, "rejected", path)

    assert storage.list_jobs(path) == [
        analyst,
        make_job(role="Data Engineer", status="rejected"),
    ]
    # The link and the date keep their Excel formatting
    sheet = load_workbook(path).active
    assert sheet.cell(3, storage.LINK_COLUMN).hyperlink.target == engineer.link
    assert sheet.cell(3, storage.DATE_COLUMN).number_format == "yyyy-mm-dd"


def test_update_status_finds_the_job_after_rows_moved(tmp_path):
    path = tmp_path / "jobs.xlsx"
    # No links: openpyxl's delete_rows() leaves hyperlinks behind (Excel moves them)
    first, second = [make_job(company=name, link=None) for name in ("First", "Second")]
    storage.add_jobs([first, second], path)
    job = storage.list_jobs(path)[1]
    workbook = load_workbook(path)
    workbook.active.delete_rows(2)  # "Second" moves up from row 3 to row 2
    workbook.save(path)

    storage.update_status(job, "interview", path)

    assert storage.list_jobs(path) == [
        make_job(company="Second", link=None, status="interview")
    ]


@pytest.mark.parametrize(
    "saved",
    [
        [make_job(company="Globex")],  # the job isn't there
        [make_job(), make_job()],  # it's there twice, so which one is unclear
    ],
)
def test_update_status_refuses_without_exactly_one_match(tmp_path, saved):
    path = tmp_path / "jobs.xlsx"
    storage.add_jobs(saved, path)

    with pytest.raises(storage.JobNotFoundError, match="Nothing was changed"):
        storage.update_status(make_job(), "rejected", path)
    assert storage.list_jobs(path) == saved


def test_update_status_refuses_an_unknown_status(tmp_path):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    with pytest.raises(ValidationError):
        storage.update_status(make_job(), "offer", path)
    assert storage.list_jobs(path) == [make_job()]


def test_update_status_on_a_locked_file_changes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    storage.add_job(make_job(), path)

    def locked_save(self, filename):
        raise PermissionError("file is locked")

    monkeypatch.setattr(Workbook, "save", locked_save)

    with pytest.raises(storage.FileLockedError):
        storage.update_status(make_job(), "rejected", path)
    assert storage.list_jobs(path) == [make_job()]
