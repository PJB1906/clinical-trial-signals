import json

import pytest
import requests
from pydantic import BaseModel, ValidationError

from signals import config, openrouter


class City(BaseModel):
    name: str


@pytest.fixture
def fake_openrouter(monkeypatch):
    """Answers with `reply` instead of calling OpenRouter, and remembers what was sent."""
    sent = {}

    def answer_with(reply, status=200):
        def fake_post(session, url, json=None, headers=None, timeout=None):
            sent.update(url=url, body=json, headers=headers)
            response = requests.Response()
            response.status_code = status
            response._content = dumps(reply)
            return response
        monkeypatch.setattr(requests.Session, "post", fake_post)
        return sent

    dumps = lambda reply: json.dumps(reply).encode()
    return answer_with


def chat_reply(content, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason, "message": {"content": content}}]}


def test_texts_are_only_sent_to_providers_that_do_not_collect_data(fake_openrouter):
    sent = fake_openrouter({"data": [{"index": 0, "embedding": [1, 0]}]})
    openrouter.embed(["a text"])
    assert sent["body"]["provider"]["data_collection"] == "deny"
    sent = fake_openrouter(chat_reply('{"name": "Pune"}'))
    openrouter.ask("system", "user", City)
    assert sent["body"]["provider"]["data_collection"] == "deny"


def test_embeddings_come_back_in_the_order_of_the_texts(fake_openrouter):
    fake_openrouter({"data": [{"index": 1, "embedding": [2]}, {"index": 0, "embedding": [1]}]})
    assert openrouter.embed(["first", "second"]) == [[1], [2]]
    with pytest.raises(ValueError, match="Asked for 3 embeddings, got 2"):
        openrouter.embed(["first", "second", "third"])


def test_an_answer_in_the_wrong_shape_is_an_error(fake_openrouter):
    fake_openrouter(chat_reply('{"name": "Pune"}'))
    assert openrouter.ask("system", "user", City).name == "Pune"
    fake_openrouter(chat_reply('{"town": "Pune"}'))
    with pytest.raises(ValidationError):
        openrouter.ask("system", "user", City)
    fake_openrouter(chat_reply('{"name": "Pu', finish_reason="length"))
    with pytest.raises(ValueError, match="did not finish"):
        openrouter.ask("system", "user", City)


def test_the_reason_of_an_error_is_shown(fake_openrouter):
    fake_openrouter({"error": {"message": "Insufficient credits"}}, status=402)
    with pytest.raises(requests.HTTPError, match="402.*Insufficient credits"):
        openrouter.embed(["a text"])


def test_the_key_is_sent_only_if_there_is_one(fake_openrouter, monkeypatch):
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    assert "Authorization" not in call(fake_openrouter)
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "a-key")
    assert call(fake_openrouter)["Authorization"] == "Bearer a-key"


def call(fake_openrouter):
    sent = fake_openrouter({"data": [{"index": 0, "embedding": [1]}]})
    openrouter.embed(["a text"])
    return sent["headers"]
