"""Minimal OpenAI-compatible chat client. Works with Groq, Ollama (/v1) and similar APIs."""
import json
from collections.abc import Iterator

import httpx

from . import config


class LLMError(RuntimeError):
    pass


def _headers() -> dict:
    h = {"Content-Type": "application/json"}
    if config.LLM_API_KEY:
        h["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return h


def _check_configured() -> None:
    if not config.LLM_BASE_URL or not config.LLM_MODEL:
        raise LLMError("No LLM configured. Set GROQ_API_KEY, or run Ollama locally.")
    if config.LLM_PROVIDER == "groq" and not config.LLM_API_KEY:
        raise LLMError("GROQ_API_KEY is not set.")


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        try:
            body = resp.read().decode(errors="replace")[:300]
        except Exception:  # pragma: no cover
            body = ""
        raise LLMError(f"LLM provider returned HTTP {resp.status_code}: {body}")


def complete(messages: list[dict], temperature: float = 0.0, max_tokens: int = 256) -> str:
    _check_configured()
    try:
        resp = httpx.post(
            f"{config.LLM_BASE_URL}/chat/completions",
            headers=_headers(),
            json={"model": config.LLM_MODEL, "messages": messages,
                  "temperature": temperature, "max_tokens": max_tokens},
            timeout=config.LLM_TIMEOUT,
        )
    except httpx.HTTPError as e:
        raise LLMError(f"Could not reach LLM at {config.LLM_BASE_URL}: {e}") from e
    _raise_for(resp)
    return resp.json()["choices"][0]["message"]["content"] or ""


def stream(messages: list[dict], temperature: float = 0.2, max_tokens: int = 700) -> Iterator[str]:
    _check_configured()
    try:
        with httpx.stream(
            "POST",
            f"{config.LLM_BASE_URL}/chat/completions",
            headers=_headers(),
            json={"model": config.LLM_MODEL, "messages": messages, "stream": True,
                  "temperature": temperature, "max_tokens": max_tokens},
            timeout=config.LLM_TIMEOUT,
        ) as resp:
            _raise_for(resp)
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content")
                except (ValueError, KeyError, IndexError):
                    continue
                if delta:
                    yield delta
    except httpx.HTTPError as e:
        raise LLMError(f"Could not reach LLM at {config.LLM_BASE_URL}: {e}") from e
