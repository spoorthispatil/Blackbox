"""LLM access layer (Module 4/5/7/8/9).

Three providers are supported and selected through ``LLM_PROVIDER``:

* ``openai``    - OpenAI Chat Completions (also works with compatible gateways)
* ``anthropic`` - Anthropic Messages API
* ``offline``   - no network; callers use the deterministic heuristic engines

``LLMClient.available()`` is the single switch every backend module checks, so
the application is fully functional (analysis, reconstruction, probe,
evaluation) without any API key, and upgrades automatically once one is set.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import requests

import config
from utils.logger import get_logger

log = get_logger("llm")


class LLMError(RuntimeError):
    """Raised when a configured provider fails; callers fall back if sensible."""


@dataclass
class LLMReply:
    text: str
    provider: str
    model: str


class LLMClient:
    def __init__(self) -> None:
        self.provider = config.LLM_PROVIDER
        self.model = ""
        self._reason = ""
        self._resolve()

    def _resolve(self) -> None:
        if self.provider == "openai":
            if config.OPENAI_API_KEY:
                self.model = config.OPENAI_MODEL
            else:
                self._reason = "OPENAI_API_KEY is not set."
        elif self.provider == "anthropic":
            if config.ANTHROPIC_API_KEY:
                self.model = config.ANTHROPIC_MODEL
            else:
                self._reason = "ANTHROPIC_API_KEY is not set."
        elif self.provider != "offline":
            self._reason = f"Unknown LLM_PROVIDER '{self.provider}'."

    # -- capabilities -------------------------------------------------------
    def available(self) -> bool:
        return bool(self.model)

    def status(self) -> dict:
        if self.available():
            return {"provider": self.provider, "model": self.model, "ready": True, "reason": ""}
        reason = self._reason or "Offline mode selected: using the built-in deterministic engine."
        return {"provider": "offline", "model": "heuristic-engine", "ready": False, "reason": reason}

    # -- single entry point -------------------------------------------------
    def complete(self, system: str, user: str, max_tokens: int = 1600, temperature: float = 0.1) -> LLMReply:
        if not self.available():
            raise LLMError(self.status()["reason"])
        if self.provider == "openai":
            return self._openai(system, user, max_tokens, temperature)
        return self._anthropic(system, user, max_tokens, temperature)

    def complete_json(self, system: str, user: str, max_tokens: int = 1600) -> dict:
        reply = self.complete(
            system + "\n\nReply with a single valid JSON object and no markdown fences.", user, max_tokens
        )
        return extract_json(reply.text)

    # -- providers ----------------------------------------------------------
    def _openai(self, system: str, user: str, max_tokens: int, temperature: float) -> LLMReply:
        try:
            resp = requests.post(
                f"{config.OPENAI_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=120,
            )
        except requests.RequestException as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"OpenAI API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as exc:
            raise LLMError("Unexpected OpenAI response shape.") from exc
        return LLMReply(text.strip(), "openai", self.model)

    def _anthropic(self, system: str, user: str, max_tokens: int, temperature: float) -> LLMReply:
        try:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": config.ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "system": system,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=120,
            )
        except requests.RequestException as exc:
            raise LLMError(f"Anthropic request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"Anthropic API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        if not text:
            raise LLMError("Empty Anthropic response.")
        return LLMReply(text.strip(), "anthropic", self.model)


def extract_json(text: str) -> dict:
    """Parse the first JSON object in an LLM reply, tolerating code fences."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"LLM did not return valid JSON: {exc}") from exc
    raise LLMError("LLM reply contained no JSON object.")


_client: LLMClient | None = None


def get_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
