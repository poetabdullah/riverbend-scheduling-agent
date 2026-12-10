"""Text a patient may hear: the seed, fixed phrases, recorded replies, made-up sentences."""

from __future__ import annotations

import json
from pathlib import Path

from riverbend.voice.interruptions import FIXED_LINES as INTERRUPTION_LINES
from riverbend.voice.lifecycle import FIXED_LINES as LIFECYCLE_LINES

ROOT = Path(__file__).resolve().parents[2]
GREETING = "Hello, this is the Riverbend General Hospital scheduling assistant. How can I help?"
# Fictional names only; each is a case the lexicon is likely to lack.
NAMES = ("Jordan Smith", "Xiomara Nguyen", "Siobhan O'Neil", "Mohammed Al-Rashid", "Zoe Quigley")


def strings(node: object) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [text for value in node.values() for text in strings(value)]
    if isinstance(node, list):
        return [text for value in node for text in strings(value)]
    return []


def seed_strings() -> list[str]:
    seed = json.loads((ROOT / "data" / "seed.json").read_text(encoding="utf-8"))
    return [text for text in strings(seed) if any(ch.isalpha() for ch in text)]


def recorded_replies() -> list[str]:
    """Every reply the model gave in the recorded conversations."""
    found: list[str] = []
    for path in sorted((ROOT / "tests" / "evals" / "cassettes").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for reply in data.get("replies", []) if isinstance(data, dict) else []:
            text = reply.get("text") if isinstance(reply, dict) else None
            if text:
                found.append(text)
    return found


def made_up_sentences() -> list[str]:
    code, reference = "SGPMHB10", "HO-4K7X2M"  # fixed, so a failure names the same text each run
    return [
        GREETING,
        *LIFECYCLE_LINES,
        *INTERRUPTION_LINES,
        f"You're booked for a Follow-up Visit on Monday 14 December at 12:00 PM MST. "
        f"Your confirmation code is {code}.",
        f"I've asked staff to call you. Your reference is {reference}; "
        "the number is (303) 555-0142.",
        "That's right, what's the name? I'm sorry, I didn't catch that. Can you spell it?",
        *[f"I have Jordan and {name} booked for 3:45 PM on 2 January 2027." for name in NAMES],
    ]


def everything() -> list[str]:
    return list(dict.fromkeys([*seed_strings(), *recorded_replies(), *made_up_sentences()]))
