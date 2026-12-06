import logging
from types import SimpleNamespace

import pytest

from app.services.llm import client

GOOD = (
    '{"tasks": [{"kind": "theory", "title": "T", '
    '"question": "What is it?", "confidence": 0.9}]}'
)


def make_client(response, openrouter=True):
    """Build a client without touching settings or the network."""
    llm = client.AnthropicClient.__new__(client.AnthropicClient)
    llm._openrouter = openrouter
    llm._client = SimpleNamespace(
        messages=SimpleNamespace(create=lambda **kwargs: response)
    )
    return llm


def text_response(text, stop_reason="end_turn", extra=()):
    blocks = [*extra, SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


@pytest.mark.parametrize(
    "text",
    [GOOD, f"```json\n{GOOD}\n```", f"Here you go:\n{GOOD}\nDone."],
)
def test_json_from_text_accepts_plain_and_fenced_json(text):
    assert client._json_from_text(text)["tasks"][0]["title"] == "T"


def test_json_from_text_wraps_bare_list():
    data = client._json_from_text('[{"title": "T"}]')
    assert data == {"tasks": [{"title": "T"}]}


@pytest.mark.parametrize(
    "text", ["", "no json here", '{"other": 1}', "{broken"]
)
def test_json_from_text_rejects_everything_else(text):
    assert client._json_from_text(text) is None


def test_tool_call_is_still_preferred():
    call = SimpleNamespace(
        type="tool_use",
        name="save_tasks",
        input={"tasks": []},
    )
    response = SimpleNamespace(content=[call], stop_reason="tool_use")
    batch = make_client(response)._request_batch("m", "s", [])
    assert batch.tasks == []


def test_json_text_is_used_when_there_is_no_tool_call(caplog):
    llm = make_client(text_response(f"```json\n{GOOD}\n```"))

    with caplog.at_level(logging.WARNING):
        batch = llm._request_batch("free-model", "s", [])

    assert batch.tasks[0].title == "T"
    assert "JSON text instead of" in caplog.text


def test_empty_answer_is_logged_with_diagnostics_and_raises(caplog):
    thinking = SimpleNamespace(type="thinking", thinking="hmm")
    response = text_response(
        "I will think about it", "max_tokens", extra=[thinking]
    )

    with caplog.at_level(logging.WARNING), pytest.raises(
        client.MissingToolCallError
    ):
        make_client(response)._request_batch("free-model", "s", [])

    assert "stop_reason=max_tokens" in caplog.text
    assert "'thinking', 'text'" in caplog.text
    assert "I will think about it" in caplog.text
