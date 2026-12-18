from datetime import date, timedelta

import pytest

from blocks.email_tracker import check, checked, gmail
from blocks.email_tracker.gmail import Email
from core import config, storage
from core.models import Job


def make_job(company="Acme", status="applied", date_added=date(2026, 12, 1)):
    return Job(
        company=company, role="Data Analyst", location="Berlin", country="Germany",
        work_mode="hybrid", seniority="junior", skills=[], status=status,
        date_added=date_added,
    )


def make_email(id, subject="Acme", sender="hr@mail.example"):
    return Email(id=id, sender=sender, subject=subject, received=date(2026, 12, 18), body="")


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Gives a function that runs check_email() with the inbox, AI and typing faked.

    kinds is {email id: the AI's answer, or an error to raise}. Emails are given newest
    first, like Gmail does. Returns (statuses in the table, the saved state, ids the AI saw).
    """
    jobs_path, checked_path = tmp_path / "jobs.xlsx", tmp_path / "checked.json"
    senders_path = tmp_path / "senders.txt"
    senders_path.write_text("jobradar.example", encoding="utf-8")

    def run_check(emails, kinds, answers=(), jobs=()):
        if jobs:
            storage.add_jobs(list(jobs), jobs_path)
        inbox = {email.id: email for email in emails}
        seen, typed = [], iter(answers)

        def fake_classify(sender, subject, body):
            id = subject.split()[-1]  # the tests put the id at the end of the subject
            seen.append(id)
            if isinstance(kinds[id], Exception):
                raise kinds[id]
            return kinds[id]

        monkeypatch.setattr(gmail, "connect", lambda: "connection")
        monkeypatch.setattr(gmail, "search", lambda connection, since: list(inbox))
        monkeypatch.setattr(gmail, "read_email", lambda connection, id: inbox[id])
        monkeypatch.setattr(check, "classify_email", fake_classify)
        monkeypatch.setattr("builtins.input", lambda question: next(typed))
        check.check_email(jobs_path, checked_path, senders_path)
        statuses = [job.status for job in storage.list_jobs(jobs_path)]
        return statuses, checked.load(checked_path), seen

    return run_check


def results(state):
    return {id: email.result for id, email in state.emails.items()}


def test_full_run_oldest_first(run, capsys):
    emails = [
        make_email("4", "Acme 4"),
        make_email("3", "Acme 3"),
        make_email("2", "Nothing to do with my jobs 2"),
        make_email("1", "Acme jobs for you 1", sender="Alerts <x@jobradar.example>"),
    ]

    statuses, state, seen = run(
        emails, {"3": "interview", "4": "rejection"}, ["y", "y"], [make_job()]
    )

    assert statuses == ["rejected"]  # applied -> interview -> rejected
    assert seen == ["3", "4"]  # no AI for the alert or the unrelated email
    assert results(state) == {"1": "other", "3": "updated", "4": "updated"}
    assert state.first_run_done
    assert "1  named no open job" in capsys.readouterr().out


def test_remembered_emails_are_not_checked_again(run):
    run([make_email("1", "Acme 1")], {"1": "confirmation"}, jobs=[make_job()])

    _, state, seen = run([make_email("1", "Acme 1")], {})

    assert seen == []
    assert results(state) == {"1": "confirmation"}


def test_quitting_keeps_earlier_results_and_the_first_run_open(run, capsys):
    emails = [make_email("2", "Acme 2"), make_email("1", "Acme 1")]

    statuses, state, _ = run(
        emails, {"1": "confirmation", "2": "rejection"}, ["q"], [make_job()]
    )

    assert statuses == ["applied"]
    assert results(state) == {"1": "confirmation"}
    assert not state.first_run_done
    assert "Stopped" in capsys.readouterr().out


def test_an_email_the_ai_cannot_answer_comes_back(run):
    emails = [make_email("2", "Acme 2"), make_email("1", "Acme 1")]
    too_slow = check.httpx.ReadTimeout("too slow")

    _, state, _ = run(emails, {"1": too_slow, "2": "confirmation"}, jobs=[make_job()])

    assert results(state) == {"2": "confirmation"}  # it went on with the next email
    assert not state.first_run_done


@pytest.mark.parametrize(
    "inbox_error, ai_error, message",
    [
        (None, ConnectionError(), "Can't reach Ollama"),
        (check.TransportError("secret details"), None, "Gmail stopped answering"),
    ],
)
def test_lost_connections_stop_with_a_clear_message(
    run, monkeypatch, capsys, inbox_error, ai_error, message
):
    if inbox_error:
        def fail(email, senders):
            raise inbox_error

        monkeypatch.setattr(check, "is_job_alert", fail)

    _, state, _ = run([make_email("1", "Acme 1")], {"1": ai_error}, jobs=[make_job()])

    printed = capsys.readouterr().out
    assert message in printed
    assert "secret details" not in printed
    assert not state.first_run_done


def test_no_open_jobs_means_no_gmail(run, capsys):
    run([make_email("1")], {}, jobs=[make_job(status="rejected")])
    assert "nothing to check" in capsys.readouterr().out


def test_search_start():
    today = date.today()
    old = make_job(date_added=date(2026, 1, 1))
    recent = make_job(date_added=today - timedelta(days=3))
    rejected = make_job(status="rejected", date_added=date(2026, 1, 1))

    assert check.search_start([old], first_run_done=False) == config.FIRST_RUN_START
    assert check.search_start([old], first_run_done=True) == today - timedelta(days=30)
    # Never earlier than the oldest open job; rejected jobs don't count
    assert check.search_start([recent, rejected], False) == recent.date_added
    assert check.search_start([rejected], False) is None
