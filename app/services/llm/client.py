"""Language model client for the Anthropic Messages API."""

import base64
import logging
from typing import Any, Protocol

import anthropic
from pydantic import ValidationError

from app.core.config import get_settings
from app.services.extraction.base import ExtractedContent
from app.services.llm.prompts import SYSTEM_PROMPT
from app.services.llm.schemas import ParsedBatch

TOOL_NAME = "save_tasks"
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5-5"
OPENROUTER_DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"
logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Interface so the model provider can be swapped or mocked."""

    def parse_tasks(
        self, contents: list[ExtractedContent], position_title: str
    ) -> ParsedBatch:
        """Turn extracted file contents into structured tasks."""


class AnthropicClient:
    """Structured parsing through Anthropic or OpenRouter."""

    def __init__(self) -> None:
        """Create the SDK client from application settings."""
        settings = get_settings()
        if settings.llm_provider == "openrouter":
            self._client = anthropic.Anthropic(
                base_url="https://openrouter.ai/api",
                auth_token=settings.openrouter_api_key.get_secret_value(),
            )
            # Older SDK versions also load ANTHROPIC_API_KEY from the env.
            self._client.api_key = None
            default_model = OPENROUTER_DEFAULT_MODEL
        else:
            self._client = anthropic.Anthropic(
                api_key=settings.anthropic_api_key
            )
            default_model = ANTHROPIC_DEFAULT_MODEL
        self._model = settings.llm_model or default_model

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
        system = SYSTEM_PROMPT.format(position=position_title)
        blocks = self._build_blocks(contents)
        try:
            return self._request_batch(system, blocks)
        except ValidationError:
            logger.warning("Invalid %s tool input, retrying once", TOOL_NAME)

        return self._request_batch(
            f"{system}\nReturn tool arguments that match the input schema. "
            "Pass `tasks` as a JSON array, including when it is empty.",
            blocks,
        )

    def _request_batch(
        self, system: str, blocks: list[dict[str, Any]]
    ) -> ParsedBatch:
        """Request and validate one tool response."""
        response = self._client.messages.create(
            model=self._model,
            max_tokens=8000,
            system=system,
            tools=[
                {
                    "name": TOOL_NAME,
                    "description": "Save the normalized tasks.",
                    "input_schema": ParsedBatch.model_json_schema(),
                }
            ],
            tool_choice={"type": "tool", "name": TOOL_NAME},
            messages=[{"role": "user", "content": blocks}],
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == TOOL_NAME:
                return ParsedBatch.model_validate(block.input)
        return ParsedBatch(rejected_reason="Model returned no tool call.")
