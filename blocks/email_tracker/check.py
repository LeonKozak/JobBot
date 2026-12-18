"""Block 3: the check-email command. Goes through new emails, oldest first."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import httpx
from google.auth.exceptions import TransportError
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error
from pydantic import ValidationError

from blocks.email_tracker import checked, gmail
from blocks.email_tracker.classify import classify_email
from blocks.email_tracker.match import find_jobs, is_job_alert, load_job_alert_senders
from blocks.email_tracker.review import Quit, review_email
from core import config, storage

PROGRESS_EVERY = 50  # print a progress line after this many emails


def check_email(
    jobs_path: Path = config.JOBS_FILE,
    checked_path: Path = config.CHECKED_EMAILS_FILE,
    senders_path: Path = config.JOB_ALERT_SENDERS_FILE,
) -> None:
    """Run the check, and explain in plain words why it stopped if something fails.

    Every result is saved at once, so running the command again always continues.
    """
    counts = Counter()  # {what happened: how many emails}
    try:
        _check(counts, jobs_path, checked_path, senders_path)
    except Quit:
        print("\nStopped. Run the command again to continue.")
    except storage.FileLockedError as error:
        print(error)
    except ConnectionError:
        print("\nCan't reach Ollama. Start the Ollama app and run the command again.")
    except FileNotFoundError as error:
        print(f"Can't find {error.filename}.")
    except (HttpError, HttpLib2Error, TransportError, TimeoutError) as error:
        # Only the error's type: its text can hold details of my Google project
        print(f"\nGmail stopped answering ({type(error).__name__}). Run the command again.")
    if counts:
        print("\nSummary:")
        for what, count in counts.most_common():
            print(f"{count:>5}  {what}")


def _check(
    counts: Counter, jobs_path: Path, checked_path: Path, senders_path: Path
) -> None:
    """Go through every email that wasn't checked before."""
    jobs = storage.list_jobs(jobs_path)
    state = checked.load(checked_path)
    since = search_start(jobs, state.first_run_done)
    if since is None:
        print("No open jobs in the table, so there is nothing to check.")
        return
    alert_senders = load_job_alert_senders(senders_path)
    if not alert_senders:
        print(f"Tip: list job-alert senders in {senders_path} to skip them (much faster).")

    connection = gmail.connect()
    ids = [id for id in gmail.search(connection, since) if id not in state.emails]
    ids.reverse()  # Gmail gives the newest first; an invite should come before a rejection
    print(f"{len(ids)} emails to check since {since}.")

    come_back = False  # True if a matching email must be tried again next time
    for number, message_id in enumerate(ids, start=1):
        if number % PROGRESS_EVERY == 0:
            print(f"... {number} of {len(ids)}")
        email = gmail.read_email(connection, message_id)
        if is_job_alert(email, alert_senders):
            checked.remember(state, message_id, "other", checked_path)
            counts["other (job-alert senders, not shown)"] += 1
            continue
        matches = find_jobs(email, jobs)
        if not matches:
            counts["named no open job (not remembered)"] += 1
            continue

        try:
            kind = classify_email(email.sender, email.subject, email.body)
        except (ValidationError, httpx.TimeoutException):
            # No valid answer after the retries, or the model took too long
            counts["AI gave no answer (will be tried again)"] += 1
            come_back = True
            continue
        result = review_email(email, kind, matches, jobs_path)
        if result is None:
            counts["not saved (will be tried again)"] += 1
            come_back = True
            continue
        checked.remember(state, message_id, result, checked_path)
        counts[result] += 1
        if result == "updated":
            jobs = storage.list_jobs(jobs_path)  # so the next email sees the new status

    if not come_back:
        checked.finish_first_run(state, checked_path)


def search_start(jobs: list, first_run_done: bool) -> date | None:
    """Return the date to search from, or None if no job is open.

    Normally 30 days ago, or config.FIRST_RUN_START until one run has finished. But never
    before my oldest open job: an email older than every job can't match any.
    """
    dates = [job.date_added for job in jobs if job.status != "rejected"]
    if not dates:
        return None
    start = config.FIRST_RUN_START
    if first_run_done:
        start = date.today() - timedelta(days=config.LATER_RUN_DAYS)
    return max(start, min(dates))  # max of two dates is the later one
