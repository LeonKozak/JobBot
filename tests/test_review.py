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
