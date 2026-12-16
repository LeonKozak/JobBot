"""Settings for JobBot. The only place they are defined."""

from pathlib import Path

JOBS_FILE = Path("data/jobs.xlsx")  # my real table (git-ignored); tests never use it

OLLAMA_HOST = "http://localhost:11434"  # where the Ollama app listens on my laptop
MODEL = "qwen3.5:4b"
TIMEOUT_SECONDS = 120  # give up if the model takes longer than this
MAX_RETRIES = 2  # how many extra tries ask_json() gets if the answer is invalid
