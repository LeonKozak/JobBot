from datetime import date

import pytest

from blocks.extract import review
from core import storage
from core.models import Job

JOB = Job(
    company="Acme",
    role="Data Analyst",
    location="Berlin",
    country="Germany",
    work_mode="hybrid",
    seniority="junior",
    skills=["Python", "SQL"],
    date_added=date(2026, 12, 16),
)


def type_answer(monkeypatch, answer):
    """Make input() return this answer, as if I had typed it."""
    monkeypatch.setattr("builtins.input", lambda prompt: answer)


def test_format_job_shows_every_field():
    text = review.format_job(JOB)

    assert "Acme" in text
    assert "Python, SQL" in text
    assert "(none)" in text  # no link
    assert "2026-12-16" in text
    assert "applied" in text


@pytest.mark.parametrize("answer", ["y", "Y", " y ", "yes", "YES", " Yes "])
def test_y_or_yes_saves_the_job(tmp_path, monkeypatch, answer):
    # parametrize runs this test once for each answer in the list
    path = tmp_path / "jobs.xlsx"
    type_answer(monkeypatch, answer)

    assert review.review_and_save(JOB, path) is True
    assert storage.list_jobs(path) == [JOB]


@pytest.mark.parametrize("answer", ["n", "", "ye", "yes please", "save it"])
def test_anything_else_saves_nothing(tmp_path, monkeypatch, answer):
    path = tmp_path / "jobs.xlsx"
    type_answer(monkeypatch, answer)

    assert review.review_and_save(JOB, path) is False
    assert not path.exists()


def type_answers(monkeypatch, answers):
    """Make input() return these answers one after another."""
    answers = iter(answers)  # iter() lets next() hand them out one at a time
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))


def lock_file_for(monkeypatch, times):
    """Make the first `times` saves fail as if Excel had the file open."""
    real_add_job = storage.add_job
    calls = []

    def flaky_add_job(job, path):
        calls.append(1)
        if len(calls) <= times:
            raise storage.FileLockedError("Close jobs.xlsx in Excel and try again.")
        real_add_job(job, path)

    monkeypatch.setattr(storage, "add_job", flaky_add_job)
    return calls


def test_locked_file_is_retried_after_enter(tmp_path, monkeypatch, capsys):
    path = tmp_path / "jobs.xlsx"
    calls = lock_file_for(monkeypatch, times=1)
    type_answers(monkeypatch, ["y", ""])  # save, then Enter after closing Excel

    assert review.review_and_save(JOB, path) is True
    assert len(calls) == 2
    assert storage.list_jobs(path) == [JOB]
    # capsys captures what was printed, so we can check the message was shown
    assert "Close jobs.xlsx in Excel" in capsys.readouterr().out


def test_locked_file_can_be_cancelled(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    lock_file_for(monkeypatch, times=99)
    type_answers(monkeypatch, ["y", "", "c"])  # save, retry once, then give up

    assert review.review_and_save(JOB, path) is False
    assert not path.exists()


def test_edit_then_save_keeps_the_new_value(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    # e = edit, which field, new value, then y = save
    type_answers(monkeypatch, ["e", "company", "Acme Corp", "y"])

    assert review.review_and_save(JOB, path) is True
    [saved] = storage.list_jobs(path)
    assert saved.company == "Acme Corp"
    assert saved.role == JOB.role  # other fields stay the same


def test_edit_skills_splits_on_commas(monkeypatch):
    type_answers(monkeypatch, ["skills", "Python, Excel ,  Power BI"])

    assert review.edit_field(JOB).skills == ["Python", "Excel", "Power BI"]


def test_edit_link_to_empty_removes_it(monkeypatch):
    job = JOB.model_copy(update={"link": "https://example.com"})  # a copy with a link
    type_answers(monkeypatch, ["link", ""])

    assert review.edit_field(job).link is None


def test_edit_with_a_bad_value_changes_nothing(monkeypatch, capsys):
    type_answers(monkeypatch, ["work_mode", "office"])

    assert review.edit_field(JOB) == JOB
    assert "Not a valid work_mode" in capsys.readouterr().out


def test_edit_unknown_field_changes_nothing(monkeypatch, capsys):
    type_answers(monkeypatch, ["salary", "100k"])

    assert review.edit_field(JOB) == JOB
    assert 'no field called "salary"' in capsys.readouterr().out


def test_edit_then_cancel_saves_nothing(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    type_answers(monkeypatch, ["e", "company", "Acme Corp", "n"])

    assert review.review_and_save(JOB, path) is False
    assert not path.exists()
