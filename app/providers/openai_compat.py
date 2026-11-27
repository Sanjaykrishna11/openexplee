"""OpenAI-compatible chat provider (httpx).

Works for OpenAI, OpenRouter, DeepSeek, Groq, Ollama
(http://localhost:11434/v1) and llama.cpp servers — anything exposing
POST {base_url}/chat/completions with a Bearer key.
"""
from __future__ import annotations

import httpx

from .base import BaseProvider

DEFAULT_MODELS = {
    "https://api.openai.com/v1": "gpt-4o-mini",
    "https://openrouter.ai/api/v1": "openai/gpt-4o-mini",
    "https://api.deepseek.com/v1": "deepseek-chat",
    "https://api.groq.com/openai/v1": "llama-3.3-70b-versatile",
    "http://localhost:11434/v1": "llama3.1",
}


class OpenAICompatProvider(BaseProvider):
    def __init__(self, base_url: str, api_key: str = "", model: str | None = None,
                 name: str | None = None, timeout: float = 120.0) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or DEFAULT_MODELS.get(self.base_url, "gpt-4o-mini")
        self.name = name or f"openai-compat ({self.base_url})"
        self.timeout = timeout

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        if not self.base_url:
            raise RuntimeError("openai_compat provider: base_url is not configured")
        payload: dict = {
            "model": model or self.model,
            "messages": messages,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload, headers=headers,
                )
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"openai_compat request to {self.base_url} failed: {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise RuntimeError(
                f"openai_compat {self.base_url} returned HTTP {resp.status_code}: "
                f"{resp.text[:300]}"
            )
        try:
            data = resp.json()
            return data["choices"][0]["message"]["content"] or ""
        except Exception as exc:
            raise RuntimeError(
                f"openai_compat: unexpected response shape from {self.base_url}: "
                f"{resp.text[:300]}"
            ) from exc

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        if not self.base_url or not texts:
            return None
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(
                    f"{self.base_url}/embeddings",
                    json={"model": "text-embedding-3-small", "input": texts},
                    headers=headers,
                )
            if resp.status_code >= 400:
                return None
            data = resp.json()
            return [item["embedding"] for item in data.get("data", [])] or None
        except Exception:
            return None
