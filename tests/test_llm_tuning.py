from types import SimpleNamespace

import pytest

from app.services.llm import client
from scripts import probe_llm


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", {"temperature": 0.0}),
        ("off", {"temperature": 0.0, "reasoning": {"enabled": False}}),
        ("LOW", {"temperature": 0.0, "reasoning": {"effort": "low"}}),
        (" high ", {"temperature": 0.0, "reasoning": {"effort": "high"}}),
        ("nonsense", {"temperature": 0.0}),
    ],
)
def test_openrouter_options(value, expected):
    assert client.openrouter_options(value) == expected


def fake_client(response, seen):
    def create(**kwargs):
        seen.update(kwargs)
        return response

    return SimpleNamespace(messages=SimpleNamespace(create=create))


def test_probe_reports_thinking_only_answer_as_failure():
    response = SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking="...")],
        stop_reason="max_tokens",
        usage=SimpleNamespace(output_tokens=8000),
    )
    seen = {}

    result = probe_llm.run_variant(
        fake_client(response, seen), "m", probe_llm.VARIANTS["low"], "s", []
    )

    assert result["ok"] is False
    assert "stop=max_tokens" in result["detail"]
    assert seen["extra_body"]["reasoning"] == {"effort": "low"}
    assert seen["max_tokens"] == 8000


def test_probe_accepts_tool_call_and_json_text():
    call = SimpleNamespace(
        type="tool_use", name="save_tasks", input={"tasks": []}
    )
    tool = SimpleNamespace(content=[call], stop_reason="tool_use", usage=None)
    text = SimpleNamespace(
        content=[SimpleNamespace(type="text", text='{"tasks": []}')],
        stop_reason="end_turn",
        usage=None,
    )
    variant = probe_llm.VARIANTS["tokens16k"]

    run = probe_llm.run_variant
    first = run(fake_client(tool, {}), "m", variant, "s", [])
    second = run(fake_client(text, {}), "m", variant, "s", [])

    assert (first["ok"], first["how"]) == (True, "tool call")
    assert (second["ok"], second["how"]) == (True, "json text")
