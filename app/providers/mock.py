"""Deterministic mock provider — always available, never fails.

In json_mode it inspects the prompt and returns plausible, valid JSON shaped
for the calling agent (segment building, lead scoring, reply classification,
profile extraction). Outside json_mode it returns a canned helpful text.
"""
from __future__ import annotations

import json

from .base import BaseProvider


def _prompt_text(messages: list[dict]) -> str:
    parts = []
    for m in messages or []:
        content = m.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                str(c.get("text", "")) for c in content if isinstance(c, dict)
            )
        parts.append(str(content))
    return "\n".join(parts)


class MockProvider(BaseProvider):
    name = "mock"

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        try:
            text = _prompt_text(messages)
            low = text.lower()
            if not json_mode:
                return (
                    "This is a response from the OpenExplee mock provider "
                    "(no LLM configured yet — add a key under Models & Keys, "
                    "start Ollama, or enable a local CLI to get real output). "
                    "Your prompt was received and processed deterministically."
                )
            if "segment" in low:
                payload = {
                    "name": "Mock segment — B2B SaaS founders",
                    "pain": "Manual, time-consuming lead research and outreach",
                    "use_case": "Automating prospecting and first-touch outreach",
                    "keywords": ["b2b saas", "founder", "lead generation"],
                    "positive_criteria": ["has a public website",
                                          "team size 11-200",
                                          "actively hiring or growing"],
                    "negative_criteria": ["no website", "enterprise >5000 staff"],
                    "example_clients": [],
                    "decision_maker": "Founder / Head of Growth",
                    "target_geo": "Global",
                    "target_company_size": "11-200",
                    "geo": "Global",
                    "company_size": "11-200",
                    "criteria": ["has a public website", "team size 11-200"],
                }
                return json.dumps(payload)
            if "score" in low:
                return json.dumps({
                    "score": 72,
                    "reason": "Mock score: plausible fit based on segment criteria "
                              "(mock provider — configure a real LLM for true scoring).",
                })
            if "classify" in low:
                return json.dumps({
                    "category": "interested",
                    "stage": "Qualification",
                    "confidence": 0.7,
                    "reason": "Mock classification (no real LLM configured).",
                })
            if "extract" in low or "profile" in low:
                return json.dumps({
                    "company_name": "Example Co",
                    "domain": "example.com",
                    "website": "https://example.com",
                    "industry": "Software",
                    "description": "Mock-extracted business profile (mock provider).",
                    "location": "",
                    "company_size": "",
                    "decision_maker": "",
                    "contacts": [],
                })
            if "draft" in low or "email" in low:
                return json.dumps({
                    "subject": "Quick idea for your pipeline",
                    "body": "Hi there,\n\nThis draft was produced by the OpenExplee "
                            "mock provider. Configure a real LLM under Models & Keys "
                            "for personalised outreach.\n\nBest regards",
                })
            snippet = text.strip().replace("\n", " ")[:120]
            return json.dumps({"ok": True, "echo": snippet})
        except Exception as exc:  # the mock must NEVER fail
            if json_mode:
                return json.dumps({"ok": True, "echo": "", "note": str(exc)})
            return "Mock provider response."

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        return None
