from datetime import date

import pytest

from blocks.email_tracker import review
from blocks.email_tracker.gmail import Email
from core import storage
from core.models import Job

EMAIL = Email(
    id="1", sender="Acme <hr@acme.example>", subject="Your\x1b[2J application",
    received=date(2026, 12, 18), body="",
)


def make_job(role="Data Analyst", status="applied"):
    return Job(
        company="Acme", role=role, location="Berlin", country="Germany",
        work_mode="hybrid", seniority="junior", skills=[], status=status,
    )


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Gives a function that reviews EMAIL with my typed answers faked.

    It returns (result, the statuses in the table afterwards).
    """

    def run_review(kind, jobs, answers=()):
        path = tmp_path / "jobs.xlsx"
        storage.add_jobs(jobs, path)
        typed = iter(answers)
        # next() gives the next answer; too many questions would raise StopIteration
        monkeypatch.setattr("builtins.input", lambda question: next(typed))
        result = review.review_email(EMAIL, kind, jobs, path)
        assert list(typed) == []  # every answer was used
        return result, [job.status for job in storage.list_jobs(path)]

    return run_review


@pytest.mark.parametrize("kind, status", [("rejection", "rejected"), ("interview", "interview")])
@pytest.mark.parametrize("answer", ["y", " YES "])
def test_yes_updates_the_status(run, kind, status, answer):
    assert run(kind, [make_job()], [answer]) == ("updated", [status])


def test_no_changes_nothing(run):
    assert run("rejection", [make_job()], ["n"]) == ("declined", ["applied"])


def test_a_typo_asks_again(run):
    assert run("rejection", [make_job()], ["", "x", "n"]) == ("declined", ["applied"])


@pytest.mark.parametrize("kind", ["confirmation", "other"])
def test_other_kinds_are_only_shown(run, kind, capsys):
    assert run(kind, [make_job()]) == (kind, ["applied"])
    printed = capsys.readouterr().out
    assert "hr@acme.example" in printed
    assert "\x1b" not in printed  # no terminal codes from the email


def test_i_choose_between_several_jobs(run):
    jobs = [make_job(), make_job(role="Data Engineer")]
    assert run("rejection", jobs, ["0", "3", "2", "y"]) == ("updated", ["applied", "rejected"])


def test_none_of_the_jobs(run):
    jobs = [make_job(), make_job(role="Data Engineer")]
    assert run("rejection", jobs, ["n"]) == ("declined", ["applied", "applied"])


def test_job_that_already_has_the_status(run):
    assert run("interview", [make_job(status="interview")]) == ("unchanged", ["interview"])


def test_q_quits_without_changes(run, tmp_path):
    with pytest.raises(review.Quit):
        run("rejection", [make_job()], ["q"])
    assert storage.list_jobs(tmp_path / "jobs.xlsx") == [make_job()]


@pytest.mark.parametrize(
    "last_answers, expected", [([""], "updated"), (["c"], None)]
)
def test_locked_file_can_be_retried_or_skipped(run, monkeypatch, last_answers, expected):
    real_update = storage.update_status
    tries = []

    def locked_once(*args):
        tries.append(1)
        if len(tries) == 1:
            raise storage.FileLockedError("Close jobs.xlsx in Excel and try again.")
        real_update(*args)

    monkeypatch.setattr(storage, "update_status", locked_once)

    result, _ = run("rejection", [make_job()], ["y", *last_answers])
    assert result == expected


def test_job_missing_from_the_table_is_not_remembered(run, monkeypatch):
    def missing(*args):
        raise storage.JobNotFoundError("found 0")

    monkeypatch.setattr(storage, "update_status", missing)

    assert run("rejection", [make_job()], ["y"]) == (None, ["applied"])
