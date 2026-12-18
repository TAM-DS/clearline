"""Personal-data scrubbing. Runs before anything is embedded or sent to a model.

Client and advisor identity live in each record's metadata, where access
control can use them; they never need to be in the text.
"""
from __future__ import annotations

import re

PATTERNS = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("PHONE", re.compile(r"(?:\+?1[-. ]?)?(?:\(?\d{3}\)?[-. ]?)?\b\d{3}[-. ]\d{4}\b")),
    ("ACCOUNT", re.compile(r"\b\d{8,12}\b")),
    ("DOB", re.compile(r"\b(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:19|20)\d{2}\b")),
]


def scrub(text: str) -> tuple[str, int]:
    total = 0
    for label, pattern in PATTERNS:
        text, n = pattern.subn(f"[{label}]", text)
        total += n
    return text, total


def find_pii(text: str) -> list[str]:
    return [label for label, pattern in PATTERNS if pattern.search(text)]
