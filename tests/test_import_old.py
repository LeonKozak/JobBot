from datetime import date, datetime

from openpyxl import Workbook

from blocks.import_old import import_old
from core import storage

HEADER = ["Job Title", "Job Link", "Company Name", "Hybrid / Remote",
          "Location", "Date Applied", "Status", "Salary"]


def make_old_file(path):
    """A small made-up version of my old Applications.xlsx."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADER)
    # role, link text, company, work mode, location, date, status, salary
    sheet.append(["Data Analyst", "Apply here", "Acme", "Hybrid", "Berlin",
                  datetime(2026, 3, 1), "Applied ", "50k"])
    sheet.append(["ML Engineer", None, "Globex", None, None,
                  datetime(2026, 4, 2), "Rejected", None])
    sheet.append(["Intern", "Link", None, "Remote", "Lviv",
                  datetime(2026, 5, 3), "Interview", None])
    sheet.append([None] * len(HEADER))  # an empty row, should be skipped
    # The visible text is "Apply here"; the real URL is the hyperlink behind it
    sheet["B2"].hyperlink = "https://example.com/acme"
    sheet["B4"].hyperlink = "https://example.com/intern"
    workbook.save(path)
    return path


def test_rows_are_mapped_by_the_rules(tmp_path):
    jobs, notes = import_old.read_old_jobs(make_old_file(tmp_path / "old.xlsx"))

    assert len(jobs) == 3  # the empty row is skipped
    acme = jobs[0]
    assert acme.role == "Data Analyst"
    assert acme.company == "Acme"
    assert acme.link == "https://example.com/acme"  # the URL, not "Apply here"
    assert acme.work_mode == "hybrid"
    assert acme.location == "Berlin"
    assert acme.date_added == date(2026, 3, 1)
    assert acme.status == "applied"  # "Applied " with a space
    assert acme.country == "unknown"
    assert acme.seniority == "unknown"
    assert acme.skills == []


def test_empty_cells_become_unknown(tmp_path):
    jobs, notes = import_old.read_old_jobs(make_old_file(tmp_path / "old.xlsx"))

    globex = jobs[1]
    assert globex.work_mode == "unknown"
    assert globex.location == "unknown"
    assert globex.link is None
    assert globex.status == "rejected"

    intern = jobs[2]
    assert intern.company == "unknown"
    assert notes == ['row 4: no Company Name, set to "unknown"']


def test_summary_shows_counts_and_notes(tmp_path):
    jobs, notes = import_old.read_old_jobs(make_old_file(tmp_path / "old.xlsx"))

    summary = import_old.summarize(jobs, notes)

    assert "Found 3 jobs" in summary
    assert "applied 1" in summary and "rejected 1" in summary and "interview 1" in summary
    assert "with link:  2 of 3" in summary
    assert "2026-03-01 to 2026-05-03" in summary
    assert "row 4: no Company Name" in summary


def test_refuses_if_jobs_file_already_has_jobs(tmp_path, monkeypatch, capsys):
    old = make_old_file(tmp_path / "old.xlsx")
    jobs_path = tmp_path / "jobs.xlsx"
    jobs, notes = import_old.read_old_jobs(old)
    storage.add_job(jobs[0], jobs_path)  # jobs.xlsx already has 1 job

    def must_not_ask(prompt):
        raise AssertionError("it should stop before asking")

    monkeypatch.setattr("builtins.input", must_not_ask)

    assert import_old.import_old(old, jobs_path) is False
    assert "already has 1 jobs" in capsys.readouterr().out
    assert len(storage.list_jobs(jobs_path)) == 1  # nothing added


def test_y_imports_all_jobs(tmp_path, monkeypatch):
    old = make_old_file(tmp_path / "old.xlsx")
    jobs_path = tmp_path / "jobs.xlsx"
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")

    assert import_old.import_old(old, jobs_path) is True
    assert [job.company for job in storage.list_jobs(jobs_path)] == ["Acme", "Globex", "unknown"]


def test_anything_else_imports_nothing(tmp_path, monkeypatch):
    old = make_old_file(tmp_path / "old.xlsx")
    jobs_path = tmp_path / "jobs.xlsx"
    monkeypatch.setattr("builtins.input", lambda prompt: "n")

    assert import_old.import_old(old, jobs_path) is False
    assert not jobs_path.exists()


def test_locked_file_imports_nothing(tmp_path, monkeypatch, capsys):
    old = make_old_file(tmp_path / "old.xlsx")
    monkeypatch.setattr("builtins.input", lambda prompt: "y")

    def locked(jobs, path):
        raise storage.FileLockedError("Close jobs.xlsx in Excel and try again.")

    monkeypatch.setattr(storage, "add_jobs", locked)

    assert import_old.import_old(old, tmp_path / "jobs.xlsx") is False
    assert "Close jobs.xlsx in Excel" in capsys.readouterr().out
