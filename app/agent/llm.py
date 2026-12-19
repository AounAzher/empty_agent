"""
Tiny clients for the two free AI options. Standard library only, no SDKs.

  groq   : free online API (needs GROQ_API_KEY). Sends the task + file NAMES.
  ollama : local model on this computer. Nothing leaves the machine.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from app import config


class LLMError(Exception):
    pass


def _post(url: str, payload: dict, headers: dict | None = None) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:300]
        raise LLMError(f"AI service error {e.code}: {body}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"Could not reach the AI service: {e}") from e


def chat(messages: list[dict], provider: str | None = None) -> str:
    provider = (provider or config.PLANNER).lower()
    if provider == "groq":
        if not config.GROQ_API_KEY:
            raise LLMError("GROQ_API_KEY is not set (put it in the .env file).")
        data = _post(
            config.GROQ_URL,
            {
                "model": config.GROQ_MODEL,
                "messages": messages,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
            {"Authorization": f"Bearer {config.GROQ_API_KEY}"},
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as e:
            raise LLMError("Unexpected reply from Groq.") from e
    if provider == "ollama":
        data = _post(
            config.OLLAMA_URL,
            {"model": config.OLLAMA_MODEL, "messages": messages, "stream": False,
             "format": "json", "options": {"temperature": 0.1}},
        )
        try:
            return data["message"]["content"]
        except KeyError as e:
            raise LLMError("Unexpected reply from Ollama.") from e
    raise LLMError(f"Unknown AI provider '{provider}'.")
