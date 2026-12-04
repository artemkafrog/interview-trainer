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


class MissingToolCallError(ValueError):
    """The model response did not contain the requested tool call."""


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
        self._openrouter = settings.llm_provider == "openrouter"
        self._fallback_model = (
            settings.llm_fallback_model.strip() if self._openrouter else ""
        )
        if self._openrouter:
            self._client = anthropic.Anthropic(
                base_url="https://openrouter.ai/api",
                auth_token=settings.openrouter_api_key.get_secret_value(),
                timeout=60.0,
                max_retries=0,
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
        if self._openrouter and not self._client.auth_token:
            raise ValueError(
                "Set OPENROUTER_API_KEY for the OpenRouter provider"
            )

        system = SYSTEM_PROMPT.format(position=position_title)
        blocks = self._build_blocks(contents)
        try:
            return self._parse_with_model(self._model, system, blocks)
        except (
            anthropic.APIConnectionError,
            anthropic.APIStatusError,
            ValidationError,
            MissingToolCallError,
        ) as exc:
            if not self._fallback_model or self._fallback_model == self._model:
                raise
            if isinstance(exc, anthropic.APIStatusError):
                status = exc.status_code
                if status not in {404, 408, 429} and not 500 <= status < 600:
                    raise
                reason = f"HTTP {status}"
            else:
                reason = type(exc).__name__
            logger.warning(
                "Model %s failed (%s), using %s",
                self._model,
                reason,
                self._fallback_model,
            )
            return self._parse_with_model(self._fallback_model, system, blocks)

    def _parse_with_model(
        self, model: str, system: str, blocks: list[dict[str, Any]]
    ) -> ParsedBatch:
        """Allow one repeat when the tool arguments fail validation."""
        try:
            return self._request_batch(model, system, blocks)
        except ValidationError:
            logger.warning(
                "Invalid %s tool input from %s, retrying", TOOL_NAME, model
            )

        return self._request_batch(
            model,
            f"{system}\nReturn tool arguments that match the input schema. "
            "Pass `tasks` as a JSON array, including when it is empty.",
            blocks,
        )

    def _request_batch(
        self, model: str, system: str, blocks: list[dict[str, Any]]
    ) -> ParsedBatch:
        """Request and validate one tool response."""
        sampling = {"temperature": 0.0} if self._openrouter else None
        response = self._client.messages.create(
            model=model,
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
            extra_body=sampling,
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == TOOL_NAME:
                return ParsedBatch.model_validate(block.input)
        if self._openrouter:
            raise MissingToolCallError(
                f"Model {model} returned no {TOOL_NAME} call"
            )
        return ParsedBatch(rejected_reason="Model returned no tool call.")
