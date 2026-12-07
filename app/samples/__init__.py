"""Demonstration workflows and example payloads."""

import json
from pathlib import Path

NAMES = ("lead_processing", "customer_email", "invoice_review")


def load(name: str) -> dict:
    return json.loads((Path(__file__).parent / f"{name}.json").read_text(encoding="utf-8"))
