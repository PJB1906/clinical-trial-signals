import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import numpy
import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from signals import ask, config, models, scoring, search


class City(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


@pytest.fixture
def claude(monkeypatch):
    """A stand-in for Anthropic's server, so that the real library is tested without a key."""
    class Server(BaseHTTPRequestHandler):
        status, text, stop_reason, seen = 200, "", "end_turn", []

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            Server.seen.append({"path": self.path, "key": self.headers["x-api-key"], **body})
            reply = {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                     "content": [{"type": "text", "text": Server.text}] if Server.text else [],
                     "stop_reason": Server.stop_reason, "stop_sequence": None,
                     "usage": {"input_tokens": 1, "output_tokens": 1}}
            if Server.status != 200:
                reply = {"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}
            self.send_response(Server.status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *arguments):
            pass

    server = HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(models, "ANTHROPIC_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "a-key")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield Server
    server.shutdown()


def test_claude_answers_in_the_shape_we_ask_for(claude):
    claude.text = '{"name": "Pune"}'
    assert models.ask("Be brief.", "Where?", City) == City(name="Pune")
    request = claude.seen[-1]
    assert (request["path"], request["key"]) == ("/v1/messages", "a-key")
    assert (request["model"], request["system"]) == (config.CHAT_MODEL, "Be brief.")
    assert request["messages"] == [{"role": "user", "content": "Where?"}]


@pytest.mark.parametrize("shape, field", [
    (search.Filters, "phases"), (ask.Reply, "sources"), (scoring.Label, "urgency")])
def test_our_own_shapes_reach_claude_with_their_instructions(claude, shape, field):
    claude.text = '{"name": "not our shape"}'
    with pytest.raises(ValidationError):
        models.ask("", "A question", shape)
    schema = claude.seen[-1]["output_config"]["format"]["schema"]
    assert field in schema["required"] and schema["properties"][field]["description"]


@pytest.mark.parametrize("text, stop_reason", [("", "refusal"), ('{"name": "Pune"}', "max_tokens")])
def test_an_unfinished_answer_is_an_error(claude, text, stop_reason):
    claude.text, claude.stop_reason = text, stop_reason
    with pytest.raises(ValueError, match=stop_reason):
        models.ask("", "Where?", City)


def test_a_wrong_key_is_an_error_with_the_reason(claude):
    claude.status = 401
    with pytest.raises(anthropic.AuthenticationError, match="bad key"):
        models.ask("", "Where?", City)


def test_without_a_key_nothing_is_sent(claude, monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    before = len(claude.seen)
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        models.ask("", "Where?", City)
    assert len(claude.seen) == before


def test_every_text_gets_a_vector_that_the_database_can_store(monkeypatch):
    class SmallModel:
        def embed(self, texts):
            return (numpy.array([len(text), 0.5], dtype="float32") for text in texts)

    monkeypatch.setattr(models, "search_model", SmallModel)
    assert models.embed(["ab", "abc"]) == [[2.0, 0.5], [3.0, 0.5]]
