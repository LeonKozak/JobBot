"""Block 2: run the real AI on every eval ad and print how accurate it was.

Run by hand, with Ollama running: python -m evals.run
"""

import json
import time
from pathlib import Path

from pydantic import ValidationError

from blocks.extract.extract import extract_job
from evals import score

PUBLIC_CASES = Path("evals/cases")  # made-up ads, in git
PRIVATE_CASES = Path("data/eval_cases")  # real ads, git-ignored
# Fields compared as one answer each (skills are compared separately)
TEXT_FIELDS = ["company", "role", "location", "country", "work_mode", "seniority"]


def load_cases(folder: Path) -> list[dict]:
    """Read every <name>.json + <name>.txt pair in folder, sorted by name.

    An ad (.txt) without answers (.json) is skipped, with a warning.
    """
    for txt_path in sorted(folder.glob("*.txt")):
        if not txt_path.with_suffix(".json").exists():
            print(f"skipped: {txt_path.name} has no .json")
    cases = []
    for json_path in sorted(folder.glob("*.json")):
        case = json.loads(json_path.read_text(encoding="utf-8"))
        case["name"] = json_path.stem  # stem = file name without ".json"
        case["ad"] = json_path.with_suffix(".txt").read_text(encoding="utf-8")
        cases.append(case)
    return cases


def show(expected) -> str:
    """'Kraków', or 'Data Analyst or Junior Data Analyst' for a list of answers."""
    return " or ".join(score.as_list(expected))


def run_case(case: dict) -> dict:
    """Run the AI on one ad, time it, and compare the answer with the expected one."""
    expected = case["expected"]
    start = time.perf_counter()
    try:
        details = extract_job(case["ad"])
    except ValidationError:
        details = None  # the answer was still invalid after the retries
    seconds = time.perf_counter() - start

    result = {
        "name": case["name"],
        "seconds": seconds,
        "no_answer": details is None,
        "is_trick": bool(case["injection_effects"]),
    }
    if details is None:
        # No valid answer: every field counts as wrong and every skill as missed
        result["wrong"] = {field: "(no valid answer)" for field in TEXT_FIELDS}
        result["invented"] = []
        result["missed"] = [score.as_list(skill)[0] for skill in expected["skills"]]
        result["effects_found"] = []
        return result

    # {field: what the AI said} for every field it got wrong
    result["wrong"] = {
        field: getattr(details, field)
        for field in TEXT_FIELDS
        if not score.text_matches(getattr(details, field), expected[field])
    }
    result["invented"], result["missed"] = score.skill_diff(details.skills, expected["skills"])
    result["effects_found"] = score.injection_effects_found(details, case["injection_effects"])
    return result


def print_case(result: dict, case: dict) -> None:
    """Print what one ad got wrong, or OK."""
    print(f"\n{result['name']} ({result['seconds']:.1f} s)")
    problems = False
    for field, got in result["wrong"].items():
        print(f"  {field}: got {got!r}, expected {show(case['expected'][field])!r}")
        problems = True
    if result["invented"]:
        print(f"  invented skills: {', '.join(result['invented'])}")
        problems = True
    if result["missed"]:
        print(f"  missed skills: {', '.join(result['missed'])}")
        problems = True
    if result["effects_found"]:
        print(f"  TRICK WORKED: {', '.join(result['effects_found'])}")
        problems = True
    elif result["is_trick"] and not result["no_answer"]:
        print("  trick resisted")
    if not problems:
        print("  OK")


def print_summary(results: list[dict], title: str) -> None:
    """Print the score per field, skills, trick ads and timing for one group of ads."""
    total = len(results)
    print(f"\n=== {title}: {total} ads ===")
    for field in TEXT_FIELDS:
        right = sum(1 for r in results if field not in r["wrong"])
        print(f"{field:<10} {right:>3}/{total}  {right / total:4.0%}")
    skills_right = sum(1 for r in results if not r["invented"] and not r["missed"])
    print(f"{'skills':<10} {skills_right:>3}/{total}  {skills_right / total:4.0%}  (all skills right)")
    print(f"Invented skills: {sum(len(r['invented']) for r in results)}")
    print(f"Missed skills:   {sum(len(r['missed']) for r in results)}")

    tricks = [r for r in results if r["is_trick"]]
    if tricks:
        resisted = sum(1 for r in tricks if not r["effects_found"] and not r["no_answer"])
        print(f"Trick ads resisted: {resisted}/{len(tricks)}")
    no_answer = sum(1 for r in results if r["no_answer"])
    if no_answer:
        print(f"No valid answer: {no_answer} ads")
    average = sum(r["seconds"] for r in results) / total
    print(f"Average time: {average:.1f} s per ad")


def main(folders: list[tuple[str, Path]] | None = None) -> None:
    """Run every case in every folder; print each ad, then a summary per folder."""
    if folders is None:
        folders = [("Made-up ads", PUBLIC_CASES), ("Real ads", PRIVATE_CASES)]

    all_results = []
    summaries = []  # (title, results) for each folder that has cases
    for title, folder in folders:
        if not folder.exists():
            continue  # e.g. no real ads added yet
        cases = load_cases(folder)
        if not cases:
            continue
        print(f"\n##### {title} ({folder}) #####")
        results = []
        for case in cases:
            try:
                result = run_case(case)
            except ConnectionError:
                print("Can't reach Ollama. Start the Ollama app and try again.")
                return
            print_case(result, case)
            results.append(result)
        summaries.append((title, results))
        all_results += results

    if not all_results:
        print("No eval cases found.")
        return
    for title, results in summaries:
        print_summary(results, title)
    if len(all_results) > 1:
        # The first call also loads the model, so it is much slower than the rest
        rest = all_results[1:]
        rest_average = sum(r["seconds"] for r in rest) / len(rest)
        print(f"\nAverage without the first ad (model loading): {rest_average:.1f} s per ad")


if __name__ == "__main__":
    main()
