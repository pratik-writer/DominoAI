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

    def answer_json(self, prompt: str) -> str:
        """Same as answer() but asks Groq to constrain output to a JSON object.

        Returns the raw JSON string; callers are responsible for parsing and
        validating against a Pydantic model.
        """
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=self._temperature,
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content or "{}"
