from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ValidationError

from core import llm


class FakeClient:
    """Stands in for ollama.Client, so the test never calls the real model."""

    last_format = "not called"  # remembers what format the last chat() got
    last_options = "not called"  # and what options (e.g. temperature) it got

    def __init__(self, host, timeout):
        pass

    def chat(self, model, messages, think, format, options):
        FakeClient.last_format = format
        FakeClient.last_options = options
        # SimpleNamespace makes a quick object with attributes, so the fake answer
        # can be read the same way as a real one: response.message.content
        return SimpleNamespace(message=SimpleNamespace(content="Hello from the fake AI"))


def test_ask_returns_the_answer(monkeypatch):
    # monkeypatch swaps ollama.Client for FakeClient during this test only.
    monkeypatch.setattr(llm.ollama, "Client", FakeClient)

    assert llm.ask("Hi") == "Hello from the fake AI"
    assert FakeClient.last_format is None  # no schema means a normal text answer
    assert FakeClient.last_options is None  # no temperature means the model's default


def test_ask_passes_the_temperature_to_ollama(monkeypatch):
    monkeypatch.setattr(llm.ollama, "Client", FakeClient)

    llm.ask("Hi", temperature=0)

    assert FakeClient.last_options == {"temperature": 0}


def test_ask_passes_the_schema_to_ollama(monkeypatch):
    monkeypatch.setattr(llm.ollama, "Client", FakeClient)

    llm.ask("Hi", {"type": "object"})

    assert FakeClient.last_format == {"type": "object"}


class Pet(BaseModel):
    """A tiny made-up model, so these tests don't depend on Job."""

    name: str
    age: int


def fake_answers(monkeypatch, answers):
    """Replace llm.ask with a fake that gives these answers in order.

    Returns a list that records every question asked, so tests can count the calls.
    """
    questions = []

    def fake_ask(question, schema=None, temperature=None):
        questions.append(question)
        fake_ask.temperature = temperature  # remember it, so a test can check it
        return answers[len(questions) - 1]

    monkeypatch.setattr(llm, "ask", fake_ask)
    return questions


def test_ask_json_uses_temperature_0(monkeypatch):
    fake_answers(monkeypatch, ['{"name": "Rex", "age": 3}'])

    llm.ask_json("Describe a pet", Pet)

    assert llm.ask.temperature == 0  # llm.ask is the fake here


def test_ask_json_returns_a_checked_object(monkeypatch):
    questions = fake_answers(monkeypatch, ['{"name": "Rex", "age": 3}'])

    pet = llm.ask_json("Describe a pet", Pet)

    assert pet == Pet(name="Rex", age=3)
    assert len(questions) == 1


def test_ask_json_retries_after_an_invalid_answer(monkeypatch):
    questions = fake_answers(
        monkeypatch, ['{"name": "Rex"}', '{"name": "Rex", "age": 3}']
    )

    pet = llm.ask_json("Describe a pet", Pet)

    assert pet.age == 3
    assert len(questions) == 2


def test_ask_json_gives_up_after_max_retries(monkeypatch):
    questions = fake_answers(monkeypatch, ["not json"] * 10)

    with pytest.raises(ValidationError):
        llm.ask_json("Describe a pet", Pet)

    assert len(questions) == 1 + llm.config.MAX_RETRIES  # 1 try + 2 retries = 3
