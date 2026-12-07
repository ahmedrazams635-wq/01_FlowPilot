"""Deterministic offline provider. Keyword/regex heuristics only: NOT a language model."""

import json
import re

from app.ai.base import LLMProvider, LLMRequest, LLMResponse


class MockProvider(LLMProvider):
    name = "mock"
    model = "mock-deterministic-v1"
    is_mock = True

    def complete(self, request: LLMRequest) -> LLMResponse:
        handler = getattr(self, f"_{request.task}")
        return LLMResponse(
            text=handler(request.params), provider=self.name, model=self.model, is_mock=True, latency_ms=0
        )

    def _classify(self, p: dict) -> str:
        text = p["text"].lower()
        scores = {
            label: sum(
                1
                for k in [label, *p.get("hints", {}).get(label, [])]
                if re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", text)
            )
            for label in p["labels"]
        }
        best = max(p["labels"], key=lambda label: scores[label])
        if scores[best] == 0:
            best = p["labels"][-1]  # convention: the last label is the fallback
        return json.dumps(
            {
                "label": best,
                "confidence": 0.9 if scores[best] else 0.3,
                "reason": f"mock keyword matches: {scores[best]}",
            }
        )

    def _extract(self, p: dict) -> str:
        result = {}
        for spec in p["fields"]:
            names = [spec["name"].replace("_", " "), *spec.get("aliases", [])]
            value = None
            for name in names:
                match = re.search(
                    rf"^\s*{re.escape(name)}\s*[:=#][ \t]*(.+?)\s*$", p["text"], re.IGNORECASE | re.MULTILINE
                )
                if match:
                    value = match.group(1)
                    break
            if value is not None and spec["type"] == "number":
                cleaned = re.sub(r"[^\d.\-]", "", value)
                try:
                    value = float(cleaned)
                except ValueError:
                    value = None
            result[spec["name"]] = value
        return json.dumps(result)

    def _generate(self, p: dict) -> str:
        excerpt = " ".join(p["prompt"].split())[:200]
        return (
            "[MOCK DRAFT - no language model was used]\n\n"
            "Hello,\n\nThank you for your message. We have received it and a team member will follow up.\n\n"
            f"Request excerpt: {excerpt}\n\nKind regards,\nSupport Team"
        )

    def _summarize(self, p: dict) -> str:
        words = p["text"].split()
        clipped = " ".join(words[: p["max_words"]])
        return "[MOCK SUMMARY] " + clipped + ("..." if len(words) > p["max_words"] else "")
