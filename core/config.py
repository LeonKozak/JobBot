"""Settings for JobBot. The only place they are defined."""

from pathlib import Path

JOBS_FILE = Path("data/jobs.xlsx")  # my real table (git-ignored); tests never use it
OLD_APPLICATIONS_FILE = Path("data/Applications.xlsx")  # my old sheet, imported once
# Which emails were already checked (git-ignored); tests never use it
CHECKED_EMAILS_FILE = Path("data/checked_emails.json")

OLLAMA_HOST = "http://localhost:11434"  # where the Ollama app listens on my laptop
MODEL = "qwen3.5:4b"
TIMEOUT_SECONDS = 120  # give up if the model takes longer than this
MAX_RETRIES = 2  # how many extra tries ask_json() gets if the answer is invalid
