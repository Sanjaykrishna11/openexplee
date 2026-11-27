"""Provider protocol shared by all LLM backends."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Provider(Protocol):
    name: str

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        """Send chat messages, return the assistant's text reply."""
        ...

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """Optional embeddings; return None when unsupported."""
        ...


class BaseProvider:
    name: str = "base"

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        raise NotImplementedError

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        return None
