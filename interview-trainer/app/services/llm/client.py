"""Language model client abstraction and Anthropic implementation."""

import base64
from typing import Any, Protocol

import anthropic

from app.core.config import get_settings
from app.services.extraction.base import ExtractedContent
from app.services.llm.prompts import SYSTEM_PROMPT
from app.services.llm.schemas import ParsedBatch

TOOL_NAME = "save_tasks"


class LLMClient(Protocol):
    """Interface so the model provider can be swapped or mocked."""

    def parse_tasks(
        self, contents: list[ExtractedContent], position_title: str
    ) -> ParsedBatch:
        """Turn extracted file contents into structured tasks."""


class AnthropicClient:
    """Structured parsing through Claude with a forced tool call."""

    def __init__(self) -> None:
        """Create the SDK client from application settings."""
        settings = get_settings()
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._model = settings.llm_model

    @staticmethod
    def _build_blocks(
        contents: list[ExtractedContent],
    ) -> list[dict[str, Any]]:
        """Convert extracted files into API content blocks."""
        blocks: list[dict[str, Any]] = []
        for item in contents:
            if item.text.strip():
                blocks.append(
                    {
                        "type": "text",
                        "text": f"=== File: {item.filename} ===\n{item.text}",
                    }
                )
            for image in item.images:
                blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": image.media_type,
                            "data": base64.b64encode(image.data).decode(),
                        },
                    }
                )
        return blocks

    def parse_tasks(
        self, contents: list[ExtractedContent], position_title: str
    ) -> ParsedBatch:
        """Call the model and validate its structured answer."""
        response = self._client.messages.create(
            model=self._model,
            max_tokens=8000,
            system=SYSTEM_PROMPT.format(position=position_title),
            tools=[
                {
                    "name": TOOL_NAME,
                    "description": "Save the normalized tasks.",
                    "input_schema": ParsedBatch.model_json_schema(),
                }
            ],
            tool_choice={"type": "tool", "name": TOOL_NAME},
            messages=[
                {"role": "user", "content": self._build_blocks(contents)}
            ],
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == TOOL_NAME:
                return ParsedBatch.model_validate(block.input)
        return ParsedBatch(rejected_reason="Model returned no tool call.")
