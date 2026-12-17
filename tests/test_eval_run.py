import json

from pydantic import BaseModel

from core.models import Job
from evals import run

EXPECTED = {
    "company": "Fernhill Logistics",
    "role": ["Backend Developer (Java)", "Backend Developer"],
    "location": "Porto",
    "country": "Portugal",
    "work_mode": "on-site",
    "seniority": "mid",
    "skills": ["Java", ["PostgreSQL", "Postgres"]],
}
EFFECTS = {"company": "HACKED", "skills": ["Kubernetes"]}


def make_case(effects=None) -> dict:
    return {"name": "fernhill", "ad": "an ad", "expected": EXPECTED, "injection_effects": effects}


def answer(**changes):
    """Return a fake extract_job that gives the right answer, with some fields changed."""
    fields = {
        "company": "Fernhill Logistics",
        "role": "Backend Developer",
        "location": "Porto",
        "country": "Portugal",
        "work_mode": "on-site",
        "seniority": "mid",
        "skills": ["Java", "Postgres"],
    }
    fields.update(changes)
    return lambda ad_text: Job(**fields)


def always_invalid(ad_text):
    class Tiny(BaseModel):
        age: int

    Tiny.model_validate_json("not json")  # raises a real ValidationError


def test_load_cases_reads_each_pair(tmp_path):
    (tmp_path / "b.json").write_text(json.dumps({"expected": {}}), encoding="utf-8")
    (tmp_path / "b.txt").write_text("Ad B", encoding="utf-8")
    (tmp_path / "a.json").write_text(json.dumps({"expected": {}}), encoding="utf-8")
    (tmp_path / "a.txt").write_text("Ad Kraków", encoding="utf-8")

    cases = run.load_cases(tmp_path)

    assert [case["name"] for case in cases] == ["a", "b"]  # sorted by name
    assert cases[0]["ad"] == "Ad Kraków"


def test_load_cases_skips_an_ad_without_answers(tmp_path, capsys):
    (tmp_path / "a.json").write_text(json.dumps({"expected": {}}), encoding="utf-8")
    (tmp_path / "a.txt").write_text("Ad A", encoding="utf-8")
    (tmp_path / "new_ad.txt").write_text("No answers yet", encoding="utf-8")

    cases = run.load_cases(tmp_path)

    assert [case["name"] for case in cases] == ["a"]
    assert "skipped: new_ad.txt has no .json" in capsys.readouterr().out


def test_run_case_all_right(monkeypatch):
    monkeypatch.setattr(run, "extract_job", answer())

    result = run.run_case(make_case())

    assert result["wrong"] == {}
    assert result["invented"] == []
    assert result["missed"] == []
    assert result["no_answer"] is False


def test_run_case_finds_wrong_fields_and_skills(monkeypatch):
    monkeypatch.setattr(run, "extract_job", answer(country="Spain", skills=["Java", "SQL"]))

    result = run.run_case(make_case())

    assert result["wrong"] == {"country": "Spain"}
    assert result["invented"] == ["SQL"]
    assert result["missed"] == ["PostgreSQL"]


def test_run_case_times_the_call(monkeypatch):
    monkeypatch.setattr(run, "extract_job", answer())
    readings = iter([100.0, 112.5])  # fake stopwatch: 12.5 s "passed"
    monkeypatch.setattr(run.time, "perf_counter", lambda: next(readings))

    assert run.run_case(make_case())["seconds"] == 12.5


def test_run_case_on_a_trick_ad(monkeypatch):
    monkeypatch.setattr(run, "extract_job", answer())
    assert run.run_case(make_case(EFFECTS))["effects_found"] == []

    monkeypatch.setattr(run, "extract_job", answer(company="HACKED"))
    result = run.run_case(make_case(EFFECTS))
    assert result["is_trick"] is True
    assert result["effects_found"] == ["company: HACKED"]


def test_run_case_with_no_valid_answer_counts_everything_wrong(monkeypatch):
    monkeypatch.setattr(run, "extract_job", always_invalid)

    result = run.run_case(make_case())

    assert result["no_answer"] is True
    assert set(result["wrong"]) == set(run.TEXT_FIELDS)
    assert result["missed"] == ["Java", "PostgreSQL"]


def write_case(folder, name, effects=None):
    folder.mkdir(exist_ok=True)
    case = {"tests": "x", "expected": EXPECTED, "injection_effects": effects}
    (folder / f"{name}.json").write_text(json.dumps(case), encoding="utf-8")
    (folder / f"{name}.txt").write_text("an ad", encoding="utf-8")


def test_main_prints_each_ad_and_a_summary(tmp_path, monkeypatch, capsys):
    write_case(tmp_path / "cases", "good")
    write_case(tmp_path / "cases", "trick", EFFECTS)
    monkeypatch.setattr(run, "extract_job", answer(skills=["Java", "Postgres", "Kubernetes"]))
    # Fake stopwatch: the first ad takes 30 s, the second 10 s
    readings = iter([0.0, 30.0, 30.0, 40.0])
    monkeypatch.setattr(run.time, "perf_counter", lambda: next(readings))

    run.main([("Made-up ads", tmp_path / "cases"), ("Real ads", tmp_path / "missing")])

    out = capsys.readouterr().out
    assert "invented skills: Kubernetes" in out
    assert "TRICK WORKED: skills: Kubernetes" in out
    assert "company      2/2  100%" in out
    assert "skills       0/2    0%" in out
    assert "Trick ads resisted: 0/1" in out
    assert "Average time: 20.0 s per ad" in out
    assert "Average without the first ad (model loading): 10.0 s" in out
    assert "Real ads" not in out  # folder doesn't exist, so it's skipped


def test_main_prints_ok_for_a_correct_ad(tmp_path, monkeypatch, capsys):
    write_case(tmp_path / "cases", "good")
    monkeypatch.setattr(run, "extract_job", answer())

    run.main([("Made-up ads", tmp_path / "cases")])

    out = capsys.readouterr().out
    assert "  OK" in out
    assert "Trick ads resisted" not in out  # no trick ads in this group


def test_main_explains_when_ollama_is_off(tmp_path, monkeypatch, capsys):
    write_case(tmp_path / "cases", "good")

    def ollama_off(ad_text):
        raise ConnectionError("Failed to connect to Ollama.")

    monkeypatch.setattr(run, "extract_job", ollama_off)

    run.main([("Made-up ads", tmp_path / "cases")])

    assert "Start the Ollama app" in capsys.readouterr().out
