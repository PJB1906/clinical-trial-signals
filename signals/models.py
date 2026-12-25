"""The two AI models: a small one on this computer for the search, and Claude for the answers."""
from functools import cache
from pathlib import Path

import anthropic
from fastembed import TextEmbedding
from pydantic import BaseModel

from signals import config

# Written here because a cloud session can have another address in its own settings.
ANTHROPIC_URL = "https://api.anthropic.com"


class NoAnswer(ValueError):
    """The model stopped before its answer was complete, or refused to give one."""


@cache
def search_model() -> TextEmbedding:
    """Downloaded once, about 70 MB. After that it needs no internet, no key and no money."""
    # The usual folder is a temporary one, so the model would be downloaded again and again.
    folder = Path.home() / ".cache" / "signals"
    return TextEmbedding(config.EMBEDDING_MODEL, cache_dir=str(folder))


def embed(texts: list[str]) -> list[list[float]]:
    """One vector for each text. Texts with a similar meaning get similar vectors."""
    return [vector.tolist() for vector in search_model().embed(texts)]


def ask(system: str, user: str, shape: type[BaseModel]) -> BaseModel:
    """Ask Claude for an answer in a fixed shape. Another shape is an error."""
    if not config.ANTHROPIC_API_KEY:
        raise ValueError("There is no ANTHROPIC_API_KEY in the .env file")
    # The library itself tries again after a rate limit, a server error or a lost connection.
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, base_url=ANTHROPIC_URL)
    reply = client.messages.parse(
        model=config.CHAT_MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_format=shape,
    )
    if reply.stop_reason != "end_turn" or reply.parsed_output is None:
        raise NoAnswer(f"Claude did not give a full answer: {reply.stop_reason}")
    return reply.parsed_output
