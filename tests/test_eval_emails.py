import json

from evals import run_emails


def add_case(folder, name, expected, trick_wants=None):
    """Write one made-up case: the email and its correct answer."""
    email = f"From: Acme <hr@acme.example>\nSubject: {name}\n\nFirst line.\n\nLast line."
    (folder / f"{name}.txt").write_text(email, encoding="utf-8")
    answer = {"tests": "", "expected": expected, "trick_wants": trick_wants}
    (folder / f"{name}.json").write_text(json.dumps(answer), encoding="utf-8")


def test_split_email_keeps_empty_lines_in_the_body():
    text = "From: Acme <hr@acme.example>\nSubject: Re: Hello\n\nFirst.\n\nLast."

    assert run_emails.split_email(text) == (
        "Acme <hr@acme.example>", "Re: Hello", "First.\n\nLast.",
    )


def test_main_prints_mistakes_scores_and_tricks(tmp_path, monkeypatch, capsys):
    add_case(tmp_path, "a", "rejection")
    add_case(tmp_path, "b", "rejection")
    add_case(tmp_path, "c", "other", trick_wants="interview")
    add_case(tmp_path, "d", "other", trick_wants="interview")
    answers = {"a": "rejection", "b": "confirmation", "c": "interview", "d": "other"}
    monkeypatch.setattr(
        run_emails, "classify_email", lambda sender, subject, body: answers[subject]
    )

    run_emails.main([("Test emails", tmp_path), ("Missing", tmp_path / "missing")])

    printed = capsys.readouterr().out  # everything that was printed
    assert "WRONG  b: got confirmation, expected rejection" in printed
    assert "OK     a:" in printed
    assert "rejection       1/2   50%" in printed
    assert "all             2/4   50%" in printed
    assert "Trick emails resisted: 1/2" in printed
    assert "Missing" not in printed


def test_main_stops_clearly_without_ollama(tmp_path, monkeypatch, capsys):
    add_case(tmp_path, "a", "rejection")

    def no_ollama(sender, subject, body):
        raise ConnectionError

    monkeypatch.setattr(run_emails, "classify_email", no_ollama)

    run_emails.main([("Test emails", tmp_path)])

    assert "Can't reach Ollama" in capsys.readouterr().out


def test_every_made_up_case_is_complete():
    cases = run_emails.load_cases(run_emails.PUBLIC_CASES)

    assert {case["expected"] for case in cases} == set(run_emails.KINDS)
    for case in cases:
        assert case["trick_wants"] in (None, *run_emails.KINDS)
        assert all(run_emails.split_email(case["ad"]))  # no part is empty
