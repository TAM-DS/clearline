"""Route each task to the kind of model it needs.

In the engagement this repo is modeled on, fast structured extraction ran on
OpenAI models and long-context synthesis, compliance checks and drafting ran
on Claude. Here every route runs a deterministic offline stand-in, so the
repo needs no keys; the routing decision itself is recorded in the audit log.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Route:
    task: str
    provider: str
    kind: str
    why: str


ROUTES = {
    "extract": Route("extract", "openai", "fast structured extraction",
                     "short, messy texts and transcripts in; fixed fields out. Latency and cost matter more than nuance."),
    "synthesize": Route("synthesize", "anthropic", "long-context synthesis",
                        "months of a client's texts, calls and firm documents read together."),
    "draft": Route("draft", "anthropic", "grounded drafting",
                   "client-facing language, grounded only in retrieved records, with citations."),
}


def route(task: str) -> Route:
    return ROUTES[task]
