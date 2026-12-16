"""The only file that calls the AI model."""

import ollama
from pydantic import BaseModel, ValidationError

from core import config


def ask(question: str, schema: dict | None = None) -> str:
    """Send one question to the local model and return its answer as text.

    If a schema is given, Ollama forces the answer to be JSON in that shape.
    """
    client = ollama.Client(host=config.OLLAMA_HOST, timeout=config.TIMEOUT_SECONDS)
    response = client.chat(
        model=config.MODEL,
        messages=[{"role": "user", "content": question}],
        think=False,  # skip the model's slow "thinking" step
        format=schema,  # None means a normal text answer
    )
    return response.message.content


def ask_json(prompt: str, model: type[BaseModel]) -> BaseModel:
    """Ask for a JSON answer and return it checked by the given pydantic model.

    Tries once, plus up to config.MAX_RETRIES more times if the answer is invalid.
    If every try fails, the last ValidationError is raised.
    """
    # type[BaseModel] means "a pydantic class" (like Job), not one object made from it.
    # model_json_schema() describes that class's fields as a JSON schema for Ollama.
    schema = model.model_json_schema()
    for attempt in range(1 + config.MAX_RETRIES):
        answer = ask(prompt, schema)
        try:
            # Reads the JSON text and checks every field; raises ValidationError
            # if the JSON is broken or a field is missing or has a wrong value.
            return model.model_validate_json(answer)
        except ValidationError as error:
            last_error = error
    raise last_error
