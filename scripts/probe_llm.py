"""Find request settings that make a free OpenRouter model call the tool.

Reasoning models can spend the whole token budget on thinking and never
reach the ``save_tasks`` call. This script sends the same small request
with several settings and prints which ones work.

Usage (from the project root, with the venv active):
    env -u ALL_PROXY -u all_proxy python -m scripts.probe_llm
    python -m scripts.probe_llm --variants low,off \
        --file tests/fixtures/theory.txt

Every run spends requests from the free daily quota, so the default set
is small. The API key is read from .env and is never printed.
"""

import argparse
import pathlib
import time
from dataclasses import dataclass
from typing import Any

import anthropic
from pydantic import ValidationError

from app.core.config import get_settings
from app.services.extraction.extractors import extract
from app.services.llm import client as llm_client
from app.services.llm.prompts import SYSTEM_PROMPT
from app.services.llm.schemas import ParsedBatch

FORCED = {"type": "tool", "name": llm_client.TOOL_NAME}
AUTO = {"type": "auto"}


@dataclass(frozen=True)
class Variant:
    """One combination of request settings."""

    max_tokens: int
    reasoning: str
    tool_choice: dict[str, str]


VARIANTS: dict[str, Variant] = {
    "baseline": Variant(8000, "", FORCED),
    "low": Variant(8000, "low", FORCED),
    "off": Variant(8000, "off", FORCED),
    "tokens16k": Variant(16000, "", FORCED),
    "tokens32k": Variant(32000, "", FORCED),
    "low16k": Variant(16000, "low", FORCED),
    "auto": Variant(8000, "", AUTO),
}
DEFAULT_VARIANTS = "baseline,low,off,tokens16k"


def run_variant(
    client: anthropic.Anthropic,
    model: str,
    variant: Variant,
    system: str,
    blocks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Send one request and describe the outcome."""
    started = time.monotonic()
    result: dict[str, Any] = {"ok": False, "how": "", "detail": ""}
    try:
        response = client.messages.create(
            model=model,
            max_tokens=variant.max_tokens,
            system=system,
            tools=[
                {
                    "name": llm_client.TOOL_NAME,
                    "description": "Save the normalized tasks.",
                    "input_schema": ParsedBatch.model_json_schema(),
                }
            ],
            tool_choice=variant.tool_choice,
            messages=[{"role": "user", "content": blocks}],
            extra_body=llm_client.openrouter_options(variant.reasoning),
        )
    except anthropic.APIError as exc:
        status = getattr(exc, "status_code", "-")
        result["detail"] = f"{type(exc).__name__} {status}"
    else:
        kinds = [getattr(b, "type", "?") for b in response.content]
        usage = getattr(response, "usage", None)
        out_tokens = getattr(usage, "output_tokens", "?")
        result["detail"] = (
            f"stop={response.stop_reason} blocks={kinds} out={out_tokens}"
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == llm_client.TOOL_NAME:
                try:
                    ParsedBatch.model_validate(block.input)
                    result.update(ok=True, how="tool call")
                except ValidationError:
                    result["how"] = "tool call, invalid schema"
                break
        else:
            payload = llm_client._json_from_text(
                llm_client._response_text(response)
            )
            if payload is not None:
                result.update(ok=True, how="json text")
    result["seconds"] = round(time.monotonic() - started)
    return result


def main() -> None:
    """Run the selected variants against the configured models."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", default="tests/fixtures/theory.txt")
    parser.add_argument("--variants", default=DEFAULT_VARIANTS)
    parser.add_argument("--models", default="")
    parser.add_argument("--base-url", default="https://openrouter.ai/api")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    settings = get_settings()
    key = settings.openrouter_api_key.get_secret_value()
    if not key and "openrouter.ai" in args.base_url:
        raise SystemExit("Set OPENROUTER_API_KEY in .env first")
    models = [m.strip() for m in args.models.split(",") if m.strip()] or [
        m
        for m in (
            settings.llm_model or llm_client.OPENROUTER_DEFAULT_MODEL,
            settings.llm_fallback_model.strip(),
        )
        if m
    ]
    names = [v.strip() for v in args.variants.split(",") if v.strip()]
    unknown = [n for n in names if n not in VARIANTS]
    if unknown:
        raise SystemExit(f"Unknown variants {unknown}; use {list(VARIANTS)}")

    source = pathlib.Path(args.file)
    if not source.is_file():
        raise SystemExit(f"File not found: {args.file} (use --file)")
    content = extract(source.name, source.read_bytes())
    blocks = llm_client.AnthropicClient._build_blocks([content])
    system = SYSTEM_PROMPT.format(position="Probe")
    client = anthropic.Anthropic(
        base_url=args.base_url,
        auth_token=key or "none",
        timeout=args.timeout,
        max_retries=0,
    )
    client.api_key = None

    print(
        f"file={args.file}: {len(content.text)} chars of text, "
        f"{len(content.images)} image(s)"
    )
    worked: dict[str, list[str]] = {model: [] for model in models}
    for model in models:
        print(f"\n{model}")
        for name in names:
            result = run_variant(client, model, VARIANTS[name], system, blocks)
            mark = "OK  " if result["ok"] else "FAIL"
            print(
                f"  {mark} {name:<10} {result['seconds']:>3}s  "
                f"{result['how'] or '-':<12} {result['detail']}"
            )
            if result["ok"]:
                worked[model].append(name)

    common = [
        name
        for name in names
        if all(name in ok for ok in worked.values())
    ]
    print("\nSuggested .env lines (one setting is shared by all models):")
    if common:
        variant = VARIANTS[common[0]]
        print(f"  # variant '{common[0]}' worked for every model")
        print(f"  LLM_MAX_TOKENS={variant.max_tokens}")
        print(f"  LLM_REASONING={variant.reasoning}")
    else:
        print("  no single variant worked for all models; per model:")
        for model, ok in worked.items():
            print(f"  # {model}: {ok or 'nothing worked'}")

if __name__ == "__main__":
    main()
