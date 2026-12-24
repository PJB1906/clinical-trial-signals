"""Call AI models through OpenRouter. Which models are used is a setting."""
import requests
from pydantic import BaseModel
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from signals import config

# Waits 2, 4 and 8 seconds before trying again after a rate limit or a server error.
RETRY = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 529],
              allowed_methods=["POST"], raise_on_status=False)


def post(path: str, body: dict) -> dict:
    # In a cloud session the key is added outside the program, so having no key is not an error.
    key = config.OPENROUTER_API_KEY
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    # Only use providers that do not collect user data. This is a promise made in docs/SOURCES.md.
    body = {**body, "provider": {"data_collection": "deny", "require_parameters": True}}
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=RETRY))
        url = f"{config.OPENROUTER_URL}/{path}"
        response = session.post(url, json=body, headers=headers, timeout=120)
    if not response.ok or "error" in response.json():
        # The reply explains the problem, for example that there is no credit left.
        problem = f"OpenRouter: {response.status_code} {response.text[:300]}"
        raise requests.HTTPError(problem, response=response)
    return response.json()


def embed(texts: list[str]) -> list[list[float]]:
    """One vector for each text. Texts with a similar meaning get similar vectors."""
    reply = post("embeddings", {"model": config.EMBEDDING_MODEL, "input": texts})
    items = sorted(reply["data"], key=lambda item: item["index"])
    if len(items) != len(texts):
        raise ValueError(f"Asked for {len(texts)} embeddings, got {len(items)}")
    return [item["embedding"] for item in items]


def ask(system: str, user: str, shape: type[BaseModel]) -> BaseModel:
    """Ask the chat model for an answer in a fixed shape, and check the shape before using it."""
    schema = {"name": shape.__name__, "strict": True, "schema": shape.model_json_schema()}
    reply = post("chat/completions", {
        "model": config.CHAT_MODEL,
        "max_tokens": 4000,  # the longest answers in the tests had about 1,400
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_schema", "json_schema": schema},
    })
    choice = reply["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ValueError(f"The model did not finish its answer: {choice['finish_reason']}")
    return shape.model_validate_json(choice["message"]["content"])
