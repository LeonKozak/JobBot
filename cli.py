"""JobBot's commands. Run from the project root, e.g.: python -m cli add"""

import argparse
import time
from pathlib import Path

from pydantic import ValidationError

from blocks.email_tracker.check import check_email
from blocks.email_tracker.senders import top_senders
from blocks.extract.extract import extract_job
from blocks.extract.review import review_and_save
from blocks.import_old.import_old import import_old
from core import config

END_WORD = "END"


def read_ad() -> str:
    """Read a pasted job ad, line by line, until I type END on its own line."""
    print(f"Paste the job ad, then type {END_WORD} on its own line and press Enter:")
    lines = []
    while True:
        line = input()  # input() reads one line, so we keep reading until END
        if line.strip() == END_WORD:
            break
        lines.append(line)
    return "\n".join(lines).strip()


def add(path: Path = config.JOBS_FILE) -> None:
    """The "add" command: paste an ad, check the fields, save if I say yes."""
    ad_text = read_ad()
    if not ad_text:
        print("No job ad pasted. Nothing was saved.")
        return
    link = input("Link to the ad (press Enter to skip): ").strip() or None

    print("Reading the ad with the local model (this can take up to a minute)...")
    # perf_counter() is a stopwatch: the difference between two readings is seconds passed
    start = time.perf_counter()
    try:
        job = extract_job(ad_text)
    except ConnectionError:
        print("Can't reach Ollama. Start the Ollama app and try again.")
        return
    except ValidationError:
        print("The model's answer was invalid 3 times. Nothing was saved. Try again.")
        return

    # :.1f shows the number with one decimal, e.g. 12.3
    print(f"Read the ad in {time.perf_counter() - start:.1f} s")
    job.link = link  # the link comes from me, never from the AI
    print()
    review_and_save(job, path)


def main() -> None:
    # argparse reads the words typed after "python -m cli" and picks the command.
    # Each block adds its own command here with add_parser().
    parser = argparse.ArgumentParser(prog="python -m cli", description="JobBot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("add", help="paste a job ad and save it as a new row")
    commands.add_parser("import-old", help="one-time import of data/Applications.xlsx")
    commands.add_parser("check-email", help="find replies in Gmail and update statuses")
    commands.add_parser("top-senders", help="print who emails me most (last 30 days)")

    args = parser.parse_args()
    if args.command == "add":
        add()
    elif args.command == "import-old":
        import_old()
    elif args.command == "check-email":
        check_email()
    elif args.command == "top-senders":
        top_senders()


# This runs main() only when the file is run as a program, not when a test imports it
if __name__ == "__main__":
    main()
