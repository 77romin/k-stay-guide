"""Thin wrapper over the OpenAI-compatible Qwen endpoint."""

import json
import re
from functools import lru_cache

from openai import OpenAI

from .config import get_settings


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    s = get_settings()
    return OpenAI(api_key=s.qwen_api_key, base_url=s.qwen_base_url, timeout=60)


def _extract_json(text: str):
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def chat(model: str, messages: list[dict], json_mode: bool = False, temperature: float = 0.1):
    """Return text, or a parsed JSON object when json_mode is set (one retry on bad JSON)."""
    # Qwen hybrid-thinking models think by default; the answers here are extractive, so skip it.
    kwargs = {"model": model, "messages": messages, "temperature": temperature,
              "extra_body": {"enable_thinking": False}}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    last_err = None
    for _ in range(2):
        resp = _client().chat.completions.create(**kwargs)
        content = resp.choices[0].message.content or ""
        if not json_mode:
            return content
        try:
            return _extract_json(content)
        except (json.JSONDecodeError, ValueError) as err:
            last_err = err
    raise ValueError(f"model did not return valid JSON: {last_err}")
