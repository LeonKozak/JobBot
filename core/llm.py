"""The only file that calls the AI model."""

import ollama
from pydantic import BaseModel, ValidationError

from core import config


def ask(
    question: str, schema: dict | None = None, temperature: float | None = None
) -> str:
    """Send one question to the local model and return its answer as text.

    If a schema is given, Ollama forces the answer to be JSON in that shape.
    If a temperature is given, it sets how random the answer is (0 = no randomness);
    None keeps the model's own default.
    """
    client = ollama.Client(host=config.OLLAMA_HOST, timeout=config.TIMEOUT_SECONDS)
    # "options" holds model settings like temperature; None means "use the defaults"
    options = {"temperature": temperature} if temperature is not None else None
    response = client.chat(
        model=config.MODEL,
        messages=[{"role": "user", "content": question}],
        think=False,  # skip the model's slow "thinking" step
        format=schema,  # None means a normal text answer
        options=options,
    )
    return response.message.content


def ask_json(prompt: str, model: type[BaseModel]) -> BaseModel:
    """Ask for a JSON answer and return it checked by the given pydantic model.

    Tries once, plus up to config.MAX_RETRIES more times if the answer is invalid.
    If every try fails, the last ValidationError is raised.
    Uses temperature 0, so the same prompt gives the same answer each time.
    """
    # type[BaseModel] means "a pydantic class" (like Job), not one object made from it.
    # model_json_schema() describes that class's fields as a JSON schema for Ollama.
    schema = model.model_json_schema()
    for attempt in range(1 + config.MAX_RETRIES):
        answer = ask(prompt, schema, temperature=0)
        try:
            # Reads the JSON text and checks every field; raises ValidationError
            # if the JSON is broken or a field is missing or has a wrong value.
            return model.model_validate_json(answer)
        except ValidationError as error:
            last_error = error
    raise last_error
