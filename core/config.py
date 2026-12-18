"""Settings for JobBot. The only place they are defined."""

from datetime import date
from pathlib import Path

JOBS_FILE = Path("data/jobs.xlsx")  # my real table (git-ignored); tests never use it
OLD_APPLICATIONS_FILE = Path("data/Applications.xlsx")  # my old sheet, imported once
# Which emails were already checked (git-ignored); tests never use it
CHECKED_EMAILS_FILE = Path("data/checked_emails.json")
# Google login files (git-ignored); never print what's inside them
GMAIL_CREDENTIALS_FILE = Path("data/gmail/credentials.json")  # the app, from Google
GMAIL_TOKEN_FILE = Path("data/gmail/token.json")  # my login, written by the program
FIRST_RUN_START = date(2026, 8, 1)  # my first applications
LATER_RUN_DAYS = 30  # how far back check-email looks once a first run has finished
# Who only sends job alerts; their emails are skipped before the AI sees them. My list is
# private (git-ignored). It's a text file with one sender per line, for example:
#     alerts@jobradar.example    # with "@": this exact address
#     workcircle.example         # without "@": every address at this domain
JOB_ALERT_SENDERS_FILE = Path("data/job_alert_senders.txt")

OLLAMA_HOST = "http://localhost:11434"  # where the Ollama app listens on my laptop
MODEL = "qwen3.5:4b"
TIMEOUT_SECONDS = 120  # give up if the model takes longer than this
MAX_RETRIES = 2  # how many extra tries ask_json() gets if the answer is invalid
