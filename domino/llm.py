"""Thin wrapper around the Groq chat completions API."""

from __future__ import annotations

from groq import Groq


class LLMClient:
    def __init__(self, api_key: str, model: str, temperature: float = 0.2):
        self._client = Groq(api_key=api_key)
        self._model = model
        self._temperature = temperature

    def answer(self, prompt: str) -> str:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=self._temperature,
        )
        return resp.choices[0].message.content or ""
