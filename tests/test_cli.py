from datetime import date

from pydantic import BaseModel, ValidationError

import cli
from core import storage
from core.models import Job

AD_LINES = ["Acme is hiring a Junior Data Analyst.", "Berlin, hybrid.", "END"]


def fake_job(ad_text):
    return Job(
        company="Acme",
        role="Junior Data Analyst",
        location="Berlin",
        country="Germany",
        work_mode="hybrid",
        seniority="junior",
        skills=["Python"],
        date_added=date(2026, 12, 16),
    )


def type_answers(monkeypatch, answers):
    """Make input() return these answers one after another."""
    answers = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))


def test_read_ad_reads_lines_until_end(monkeypatch):
    type_answers(monkeypatch, AD_LINES)

    assert cli.read_ad() == "Acme is hiring a Junior Data Analyst.\nBerlin, hybrid."


def test_add_saves_the_job_with_my_link(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    monkeypatch.setattr(cli, "extract_job", fake_job)  # no real model
    type_answers(monkeypatch, AD_LINES + ["https://example.com/job", "y"])

    cli.add(path)

    [job] = storage.list_jobs(path)  # unpacks the list; fails unless exactly 1 job
    assert job.company == "Acme"
    assert job.link == "https://example.com/job"


def test_add_prints_how_long_extraction_took(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "extract_job", fake_job)
    # Fake stopwatch: first reading 100.0, second 112.34, so 12.34 s "passed"
    readings = iter([100.0, 112.34])
    monkeypatch.setattr(cli.time, "perf_counter", lambda: next(readings))
    type_answers(monkeypatch, AD_LINES + ["", "n"])

    cli.add(tmp_path / "jobs.xlsx")

    assert "Read the ad in 12.3 s" in capsys.readouterr().out


def test_add_with_no_link_and_no_saves_nothing(tmp_path, monkeypatch):
    path = tmp_path / "jobs.xlsx"
    monkeypatch.setattr(cli, "extract_job", fake_job)
    type_answers(monkeypatch, AD_LINES + ["", "n"])

    cli.add(path)

    assert not path.exists()


def test_add_with_empty_ad_stops(tmp_path, monkeypatch, capsys):
    def must_not_run(ad_text):
        raise AssertionError("the model should not be called")

    monkeypatch.setattr(cli, "extract_job", must_not_run)
    type_answers(monkeypatch, ["END"])

    cli.add(tmp_path / "jobs.xlsx")

    assert "No job ad pasted" in capsys.readouterr().out


def test_add_explains_when_ollama_is_off(tmp_path, monkeypatch, capsys):
    def ollama_off(ad_text):
        raise ConnectionError("Failed to connect to Ollama.")

    monkeypatch.setattr(cli, "extract_job", ollama_off)
    type_answers(monkeypatch, AD_LINES + [""])

    cli.add(tmp_path / "jobs.xlsx")

    assert "Start the Ollama app" in capsys.readouterr().out


def test_add_explains_when_the_answer_stays_invalid(tmp_path, monkeypatch, capsys):
    class Tiny(BaseModel):
        age: int

    def always_invalid(ad_text):
        Tiny.model_validate_json("not json")  # raises a real ValidationError

    monkeypatch.setattr(cli, "extract_job", always_invalid)
    type_answers(monkeypatch, AD_LINES + [""])

    cli.add(tmp_path / "jobs.xlsx")

    assert "invalid 3 times" in capsys.readouterr().out
