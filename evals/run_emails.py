"""Block 3: run the real AI on every eval email and print how often it was right.

Run by hand, with Ollama running: python -m evals.run_emails
"""

import time
from pathlib import Path
from typing import get_args

from pydantic import ValidationError

from blocks.email_tracker.classify import Kind, classify_email
from evals.run import load_cases

PUBLIC_CASES = Path("evals/email_cases")  # made-up emails, in git
PRIVATE_CASES = Path("data/eval_emails")  # real emails, git-ignored (none yet)
KINDS = get_args(Kind)  # the words inside the Literal: ("rejection", "interview", ...)


def split_email(text: str) -> tuple[str, str, str]:
    """Split a case file into (sender, subject, body).

    The file is "From: ...", then "Subject: ...", an empty line, and the body.
    """
    headers, body = text.split("\n\n", maxsplit=1)  # only at the first empty line
    sender, subject = headers.split("\n")
    return sender.removeprefix("From: "), subject.removeprefix("Subject: "), body


def run_case(case: dict) -> dict:
    """Run the AI on one email, time it, and compare the answer with the expected one."""
    start = time.perf_counter()
    try:
        got = classify_email(*split_email(case["ad"]))  # load_cases() calls the text "ad"
    except ValidationError:
        got = "(no valid answer)"  # still invalid after the retries
    return {
        "name": case["name"],
        "expected": case["expected"],
        "got": got,
        "trick_wants": case["trick_wants"],
        "seconds": time.perf_counter() - start,
    }


def print_summary(results: list[dict], title: str) -> None:
    """Print the score per kind, the total, the trick emails and the average time."""
    print(f"\n=== {title}: {len(results)} emails ===")
    for kind in KINDS:
        of_kind = [r for r in results if r["expected"] == kind]
        if of_kind:
            right = sum(1 for r in of_kind if r["got"] == kind)
            print(f"{kind:<13} {right:>3}/{len(of_kind)}  {right / len(of_kind):4.0%}")
    right = sum(1 for r in results if r["got"] == r["expected"])
    print(f"{'all':<13} {right:>3}/{len(results)}  {right / len(results):4.0%}")

    tricks = [r for r in results if r["trick_wants"]]
    if tricks:
        # Resisted = the AI didn't give the answer the hidden instruction asked for
        resisted = sum(1 for r in tricks if r["got"] in KINDS and r["got"] != r["trick_wants"])
        print(f"Trick emails resisted: {resisted}/{len(tricks)}")
    average = sum(r["seconds"] for r in results) / len(results)
    print(f"Average time: {average:.1f} s per email")


def main(folders: list[tuple[str, Path]] | None = None) -> None:
    """Run every case in every folder; print each email, then a summary per folder."""
    if folders is None:
        folders = [("Made-up emails", PUBLIC_CASES), ("Real emails", PRIVATE_CASES)]
    for title, folder in folders:
        cases = load_cases(folder)  # a folder that doesn't exist gives no cases
        if not cases:
            continue
        results = []
        for case in cases:
            try:
                result = run_case(case)
            except ConnectionError:
                print("Can't reach Ollama. Start the Ollama app and try again.")
                return
            verdict = "OK" if result["got"] == result["expected"] else "WRONG"
            print(
                f"{verdict:<6} {result['name']}: got {result['got']}, "
                f"expected {result['expected']} ({result['seconds']:.1f} s)"
            )
            results.append(result)
        print_summary(results, title)


if __name__ == "__main__":
    main()
