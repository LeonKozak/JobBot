"""The only file that calls the AI model."""

import ollama

from core import config


def ask(question: str) -> str:
    """Send one question to the local model and return its answer as text."""
    client = ollama.Client(host=config.OLLAMA_HOST, timeout=config.TIMEOUT_SECONDS)
    response = client.chat(
        model=config.MODEL,
        messages=[{"role": "user", "content": question}],
        think=False,  # skip the model's slow "thinking" step
    )
    return response.message.content
