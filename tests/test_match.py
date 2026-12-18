from datetime import date

import pytest

from blocks.email_tracker import match
from blocks.email_tracker.gmail import Email
from core.models import Job


def make_job(
    company="Acme", role="Data Analyst", status="applied", date_added=date(2026, 12, 1)
):
    return Job(
        company=company, role=role, location="Berlin", country="Germany",
        work_mode="hybrid", seniority="junior", skills=[], status=status,
        date_added=date_added,
    )


def make_email(sender="notify <n@mail.example>", subject="Update", body="Hello"):
    return Email(id="1", sender=sender, subject=subject, received=date(2026, 12, 18), body=body)


@pytest.mark.parametrize(
    "parts",
    [
        {"sender": "ACME Careers <x@mail.example>"},
        {"sender": "hr@acme.example"},
        {"subject": "Thanks for applying to Acme!"},
        {"body": "We at Acme have received it."},
        {"subject": "Data Analyst Application Update"},  # only the title
    ],
)
def test_email_matches_by_company_or_title(parts):
    job = make_job()
    assert match.find_jobs(make_email(**parts), [job]) == [job]


def test_company_matches_win_over_title_matches():
    acme, globex = make_job(), make_job(company="Globex")
    email = make_email(body="Acme: your Data Analyst application")

    assert match.find_jobs(email, [acme, globex]) == [acme]


def test_several_jobs_can_match():
    jobs = [make_job(), make_job(role="Data Engineer")]
    assert match.find_jobs(make_email(subject="Acme"), jobs) == jobs


@pytest.mark.parametrize("name", ["unknown", " Unknown ", "", "(unknown)"])
def test_unknown_or_empty_names_never_match(name):
    email = make_email(body="An unknown sender (unknown) wrote this")
    assert match.find_jobs(email, [make_job(company="unknown", role=name)]) == []


def test_unknown_company_never_matches():
    email = make_email(body="An unknown sender wrote this")
    assert match.find_jobs(email, [make_job(company="Unknown")]) == []


def test_parts_of_words_and_rejected_jobs_do_not_match():
    assert match.find_jobs(make_email(body="Acmesoft"), [make_job()]) == []
    assert match.find_jobs(make_email(body="Acme"), [make_job(status="rejected")]) == []


def test_bracket_ending_of_a_title_is_ignored():
    job = make_job(company="unknown", role="Data Analyst (m/f/d)")
    assert match.find_jobs(make_email(body="the Data Analyst role"), [job]) == [job]


@pytest.mark.parametrize(
    "received, matches",
    [(date(2026, 12, 16), 0), (date(2026, 12, 17), 1), (date(2026, 12, 18), 1)],
)
def test_email_must_arrive_on_or_after_the_day_i_applied(received, matches):
    job = make_job(date_added=date(2026, 12, 17))
    email = make_email(subject="Acme").model_copy(update={"received": received})
    assert len(match.find_jobs(email, [job])) == matches


@pytest.mark.parametrize(
    "sender, expected",
    [
        ("Jobs <alerts@JobRadar.example>", True),  # the exact address
        ("replies@jobradar.example", False),  # another address at the same site
        ("anyone@workcircle.example", True),  # a whole domain
        ("jobs@e.workcircle.example", True),  # and its subdomains
        ("hr@notworkcircle.example", False),
        # The name is free text, so an address in it must not count
        ('"alerts@jobradar.example" <hr@acme.example>', False),
    ],
)
def test_is_job_alert(sender, expected):
    senders = ["alerts@jobradar.example", "workcircle.example"]
    assert match.is_job_alert(make_email(sender=sender), senders) is expected


def test_skip_list_file_ignores_notes_spaces_and_capitals(tmp_path):
    path = tmp_path / "senders.txt"
    path.write_text(
        "# my list\n\n Alerts@JobRadar.example  # a note\nworkcircle.example\n",
        encoding="utf-8-sig",
    )
    assert match.load_job_alert_senders(path) == [
        "alerts@jobradar.example", "workcircle.example",
    ]


def test_no_skip_list_file_skips_nobody(tmp_path):
    assert match.load_job_alert_senders(tmp_path / "missing.txt") == []
