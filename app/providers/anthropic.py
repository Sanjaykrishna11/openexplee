"""Anthropic Messages API provider (httpx)."""
from __future__ import annotations

import httpx

from .base import BaseProvider

API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-4-5"


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str | None = None,
                 timeout: float = 120.0) -> None:
        self.api_key = api_key or ""
        self.model = model or DEFAULT_MODEL
        self.timeout = timeout

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        if not self.api_key:
            raise RuntimeError("anthropic provider: API key is not configured")
        system_parts: list[str] = []
        chat_messages: list[dict] = []
        for m in messages or []:
            role = m.get("role", "user")
            content = m.get("content", "")
            if isinstance(content, list):
                content = " ".join(
                    str(c.get("text", "")) for c in content if isinstance(c, dict)
                )
            if role == "system":
                system_parts.append(str(content))
            else:
                chat_messages.append({
                    "role": "assistant" if role == "assistant" else "user",
                    "content": str(content),
                })
        if not chat_messages:
            chat_messages = [{"role": "user", "content": ""}]
        if json_mode:
            system_parts.append(
                "Respond with valid JSON only — no prose, no markdown fences."
            )
        payload: dict = {
            "model": model or self.model,
            "max_tokens": 4096,
            "messages": chat_messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(API_URL, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"anthropic request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise RuntimeError(
                f"anthropic returned HTTP {resp.status_code}: {resp.text[:300]}"
            )
        try:
            data = resp.json()
            parts = [
                block.get("text", "")
                for block in data.get("content", [])
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            return "".join(parts)
        except Exception as exc:
            raise RuntimeError(
                f"anthropic: unexpected response shape: {resp.text[:300]}"
            ) from exc
