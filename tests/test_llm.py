from types import SimpleNamespace

from core import llm


class FakeClient:
    """Stands in for ollama.Client, so the test never calls the real model."""

    def __init__(self, host, timeout):
        pass

    def chat(self, model, messages, think):
        # SimpleNamespace makes a quick object with attributes, so the fake answer
        # can be read the same way as a real one: response.message.content
        return SimpleNamespace(message=SimpleNamespace(content="Hello from the fake AI"))


def test_ask_returns_the_answer(monkeypatch):
    # monkeypatch swaps ollama.Client for FakeClient during this test only.
    monkeypatch.setattr(llm.ollama, "Client", FakeClient)

    assert llm.ask("Hi") == "Hello from the fake AI"
