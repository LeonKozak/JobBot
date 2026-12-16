from datetime import date

import pytest
from pydantic import ValidationError

from core.models import Job, JobDetails


def valid_fields():
    """The fields the AI fills, with made-up but valid values."""
    return {
        "company": "Acme",
        "role": "Data Analyst",
        "location": "Berlin",
        "country": "Germany",
        "work_mode": "hybrid",
        "seniority": "junior",
        "skills": ["Python", "SQL"],
    }


def test_valid_job_gets_defaults():
    job = Job(**valid_fields())  # ** passes the dict's keys as named arguments

    assert job.company == "Acme"
    assert job.status == "applied"
    assert job.date_added == date.today()
    assert job.link is None


@pytest.mark.parametrize("field", ["location", "country"])
def test_location_and_country_are_required(field):
    fields = valid_fields()
    del fields[field]

    with pytest.raises(ValidationError):
        Job(**fields)


def test_location_and_country_are_required_in_the_schema():
    # The schema is what Ollama sees; "required" makes the model always fill them
    required = JobDetails.model_json_schema()["required"]
    assert "location" in required
    assert "country" in required


def test_bad_work_mode_is_rejected():
    fields = valid_fields()
    fields["work_mode"] = "office"

    # pytest.raises passes only if the code inside raises this error
    with pytest.raises(ValidationError):
        Job(**fields)


def test_job_details_has_only_the_ai_fields():
    # model_fields lists a model's field names; the AI must never see these three
    ai_fields = JobDetails.model_fields
    assert "status" not in ai_fields
    assert "date_added" not in ai_fields
    assert "link" not in ai_fields


def test_removed_status_is_rejected():
    # Only applied / interview / rejected are allowed now
    with pytest.raises(ValidationError):
        Job(**valid_fields(), status="offer")


def test_missing_company_is_rejected():
    fields = valid_fields()
    del fields["company"]

    with pytest.raises(ValidationError):
        Job(**fields)
