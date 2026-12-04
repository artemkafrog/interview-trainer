import base64
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import anthropic
import httpx
import pytest
from pydantic import ValidationError

from app.core.config import OPENROUTER_FALLBACK_MODEL, Settings
from app.services.extraction.base import ExtractedContent
from app.services.extraction.extractors import extract
from app.services.llm import client
from app.services.llm.schemas import ParsedBatch

FIXTURES = Path(__file__).parent / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text())
LIVE_FIXTURES = (
    "theory.txt",
    "practice.png",
    "sql-window-functions.png",
    "isolation-scan.pdf",
)
LIVE_CASES = [
    (name, client.OPENROUTER_DEFAULT_MODEL) for name in LIVE_FIXTURES
]
LIVE_CASES += [
    (name, OPENROUTER_FALLBACK_MODEL)
    for name in ("practice.png", "isolation-scan.pdf")
]


@pytest.mark.parametrize("filename", ("theory.txt", "practice.png"))
def test_openrouter_request(filename, monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="test-openrouter-token",
        llm_model=None,
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "other-provider-key")
    expected = EXPECTED[filename]["tasks"][0]
    data = (FIXTURES / filename).read_bytes()

    def create_message(**payload):
        assert payload["model"] == client.OPENROUTER_DEFAULT_MODEL
        assert payload["extra_body"] == {"temperature": 0.0}
        assert payload["tool_choice"] == {"type": "tool", "name": "save_tasks"}
        assert payload["tools"][0]["input_schema"] == (
            ParsedBatch.model_json_schema()
        )
        (block,) = payload["messages"][0]["content"]
        if filename.endswith(".png"):
            assert block["type"] == "image"
            assert block["source"]["media_type"] == "image/png"
            assert base64.b64decode(block["source"]["data"]) == data
        else:
            assert block["type"] == "text"
            assert data.decode() in block["text"]
        tool_call = SimpleNamespace(
            type="tool_use",
            name="save_tasks",
            input={
                "tasks": [
                    {
                        "kind": expected["kind"],
                        "title": expected["keywords"][0],
                        "question": "Пример вопроса",
                        "confidence": 0.9,
                    }
                ]
            },
        )
        return SimpleNamespace(content=[tool_call])

    real_sdk = client.anthropic.Anthropic

    def create_client(**kwargs):
        sdk = real_sdk(**kwargs)
        monkeypatch.setattr(sdk.messages, "create", create_message)
        return sdk

    monkeypatch.setattr(client.anthropic, "Anthropic", create_client)
    llm = client.AnthropicClient()
    with llm._client as sdk:
        assert str(sdk.base_url) == "https://openrouter.ai/api/"
        assert sdk.auth_headers == {
            "Authorization": "Bearer test-openrouter-token"
        }
        batch = llm.parse_tasks(
            [extract(filename, data)], EXPECTED[filename]["position"]
        )

    (task,) = batch.tasks
    assert task.kind == expected["kind"]


@pytest.mark.parametrize("second_is_valid", (True, False))
def test_retries_invalid_tool_input_once(second_is_valid, monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="test-openrouter-token",
        llm_fallback_model="",
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    filename = "sql-window-functions.png"
    case = EXPECTED[filename]
    item = case["tasks"][0]
    task = {
        "kind": item["kind"],
        "title": "ROW_NUMBER() и RANK()",
        "question": "Выберите 2 верных утверждения.\n"
        + "\n".join(item["options"]),
        "answer": "Верные варианты: 2 и 3.",
        "confidence": 0.95,
    }
    invalid = SimpleNamespace(
        content=[
            SimpleNamespace(
                type="tool_use",
                name="save_tasks",
                input={"tasks": json.dumps([task])},
            )
        ]
    )
    valid = SimpleNamespace(
        content=[
            SimpleNamespace(
                type="tool_use",
                name="save_tasks",
                input={"tasks": [task]},
            )
        ]
    )
    create = Mock(side_effect=[invalid, valid if second_is_valid else invalid])
    llm = client.AnthropicClient()
    with llm._client as sdk:
        monkeypatch.setattr(sdk.messages, "create", create)
        data = (FIXTURES / filename).read_bytes()
        contents = [extract(filename, data)]
        if second_is_valid:
            batch = llm.parse_tasks(contents, case["position"])
            assert batch.tasks[0].answer == task["answer"]
        else:
            with pytest.raises(ValidationError, match="valid list"):
                llm.parse_tasks(contents, case["position"])

    assert create.call_count == 2
    first, second = [call.kwargs for call in create.call_args_list]
    assert first["messages"] == second["messages"]
    assert "Pass `tasks` as a JSON array" in second["system"]


@pytest.mark.parametrize("status", (401, 403, 404, 429, 503))
def test_openrouter_fallback_by_status(status, monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="test-openrouter-token",
        llm_model=client.OPENROUTER_DEFAULT_MODEL,
        llm_fallback_model=OPENROUTER_FALLBACK_MODEL,
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/messages")
    response = httpx.Response(status, request=request)
    failure = anthropic.APIStatusError(
        "Upstream error", response=response, body=None
    )
    tool_call = SimpleNamespace(
        type="tool_use", name="save_tasks", input={"tasks": []}
    )
    create = Mock(side_effect=[failure, SimpleNamespace(content=[tool_call])])
    llm = client.AnthropicClient()
    with llm._client as sdk:
        monkeypatch.setattr(sdk.messages, "create", create)
        source = [ExtractedContent("question.txt", text="What is a queue?")]
        if status in {401, 403}:
            with pytest.raises(anthropic.APIStatusError) as error:
                llm.parse_tasks(source, "Python Backend Developer")
            assert error.value is failure
            assert create.call_count == 1
        else:
            assert isinstance(
                llm.parse_tasks(source, "Python Backend Developer"),
                ParsedBatch,
            )
            assert [
                call.kwargs["model"] for call in create.call_args_list
            ] == [
                client.OPENROUTER_DEFAULT_MODEL,
                OPENROUTER_FALLBACK_MODEL,
            ]


def test_openrouter_fallback_when_tool_call_is_missing(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="test-openrouter-token",
        llm_model=client.OPENROUTER_DEFAULT_MODEL,
        llm_fallback_model=OPENROUTER_FALLBACK_MODEL,
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    tool_call = SimpleNamespace(
        type="tool_use", name="save_tasks", input={"tasks": []}
    )
    create = Mock(
        side_effect=[
            SimpleNamespace(content=[]),
            SimpleNamespace(content=[tool_call]),
        ]
    )
    llm = client.AnthropicClient()
    with llm._client as sdk:
        monkeypatch.setattr(sdk.messages, "create", create)
        llm.parse_tasks(
            [ExtractedContent("question.txt", "What is a queue?")], "Backend"
        )
    assert create.call_args.kwargs["model"] == OPENROUTER_FALLBACK_MODEL


def test_openrouter_reports_missing_key_before_request(monkeypatch):
    settings = Settings(
        _env_file=None, llm_provider="openrouter", openrouter_api_key=""
    )
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    llm = client.AnthropicClient()
    with llm._client as sdk:
        create = Mock()
        monkeypatch.setattr(sdk.messages, "create", create)
        with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
            llm.parse_tasks([], "Backend")
    create.assert_not_called()


@pytest.mark.skipif(
    os.getenv("RUN_OPENROUTER_SMOKE") != "1",
    reason="Set RUN_OPENROUTER_SMOKE=1 to call OpenRouter",
)
@pytest.mark.parametrize(("filename", "model"), LIVE_CASES)
def test_openrouter_live(filename, model, monkeypatch):
    settings = Settings(
        llm_provider="openrouter", llm_model=model, llm_fallback_model=""
    )
    if not settings.openrouter_api_key.get_secret_value():
        pytest.fail("Set OPENROUTER_API_KEY in .env or in the environment")
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    case = EXPECTED[filename]
    llm = client.AnthropicClient()
    with llm._client:
        batch = llm.parse_tasks(
            [extract(filename, (FIXTURES / filename).read_bytes())],
            case["position"],
        )

    assert batch.rejected_reason is None
    (task,) = batch.tasks
    (expected,) = case["tasks"]
    assert task.kind == expected["kind"]
    text = f"{task.title} {task.question}".casefold()
    assert any(keyword in text for keyword in expected["keywords"])
    if task.kind == "theory":
        assert task.answer and task.answer.strip()
    if "solution" in expected:
        assert task.solution is None
    if "options" in expected:
        question = re.sub(r"[`*]", "", task.question)
        spelling = str.maketrans("«»“”ёЁ", '""""еЕ')
        question = " ".join(question.split()).translate(spelling)
        assert "выберите 2" in question.casefold()
        offsets = [
            question.find(option.translate(spelling))
            for option in expected["options"]
        ]
        assert all(offset >= 0 for offset in offsets), question
        assert offsets == sorted(offsets)
        answer = task.answer.casefold()
        numbers = {int(number) for number in re.findall(r"\b[1-4]\b", answer)}
        assert numbers == set(expected["correct_options"]) or all(
            term in answer for term in expected["answer_contains"]
        )
