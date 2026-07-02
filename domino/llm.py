"""Thin wrapper around Lightning AI's OpenAI-compatible chat completions API.

Credit-based billing, not rate-limited like Groq/Gemini free tiers, so no
throttling or key rotation needed here.
"""

from __future__ import annotations

import json

import httpx


_ENDPOINT = "https://lightning.ai/api/v1/chat/completions"


class LLMClient:
    def __init__(self, api_key: str, model: str, temperature: float = 0.2):
        if not api_key:
            raise ValueError("lightning api key is empty — set LIGHTNING_API_KEY in .env")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._client = httpx.Client(timeout=120.0)

    @classmethod
    def from_settings(cls, settings) -> "LLMClient":
        return cls(settings.lightning_api_key, settings.llm_model, settings.llm_temperature)

    def _call(self, prompt: str, *, json_mode: bool) -> str:
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        resp = self._client.post(
            _ENDPOINT,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            content=json.dumps(body),
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"] or ("{}" if json_mode else "")

    def answer(self, prompt: str) -> str:
        return self._call(prompt, json_mode=False)

    def answer_json(self, prompt: str) -> str:
        """Constrain output to a JSON object. Caller parses + validates."""
        return self._call(prompt, json_mode=True)
