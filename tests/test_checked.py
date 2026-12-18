import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from blocks.email_tracker import checked


def test_no_file_means_nothing_checked(tmp_path):
    state = checked.load(tmp_path / "checked.json")

    assert state.emails == {}
    assert state.first_run_done is False


def test_remembered_emails_are_read_back(tmp_path):
    path = tmp_path / "new_folder" / "checked.json"  # the folder is created too
    state = checked.load(path)

    checked.remember(state, "id1", "updated", path)
    checked.remember(state, "id2", "confirmation", path)

    saved = checked.load(path)
    assert saved == state
    assert "id1" in saved.emails
    assert saved.emails["id2"].result == "confirmation"
    assert saved.first_run_done is False  # only finish_first_run() changes this


def test_finish_first_run_is_saved_and_keeps_the_emails(tmp_path):
    path = tmp_path / "checked.json"
    state = checked.load(path)
    checked.remember(state, "id1", "other", path)

    checked.finish_first_run(state, path)

    saved = checked.load(path)
    assert saved.first_run_done is True
    assert list(saved.emails) == ["id1"]


def test_file_holds_only_id_result_and_date(tmp_path):
    path = tmp_path / "checked.json"
    checked.remember(checked.load(path), "id1", "declined", path)

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "first_run_done": False,
        "emails": {
            "id1": {"result": "declined", "checked_on": date.today().isoformat()}
        },
    }


def test_unknown_result_is_rejected_and_nothing_is_saved(tmp_path):
    path = tmp_path / "checked.json"

    with pytest.raises(ValidationError):
        checked.remember(checked.load(path), "id1", "maybe", path)
    assert not path.exists()


def test_damaged_file_raises_instead_of_starting_again(tmp_path):
    path = tmp_path / "checked.json"
    path.write_text("{ not json", encoding="utf-8")

    with pytest.raises(ValidationError):
        checked.load(path)


def test_stopping_while_saving_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "checked.json"
    state = checked.load(path)
    checked.remember(state, "id1", "other", path)

    def failing_replace(self, target):
        raise OSError("stopped")

    monkeypatch.setattr(Path, "replace", failing_replace)

    with pytest.raises(OSError):
        checked.remember(state, "id2", "other", path)
    assert list(checked.load(path).emails) == ["id1"]
