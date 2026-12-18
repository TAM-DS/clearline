"""Structured extraction: intents, action items, sentiment and injection flags.

Deterministic rules stand in for the fast extraction model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

INTENTS = {
    "roth_conversion": (r"\broth\b", "Roth conversion", "roth conversion bracket bonus"),
    "education_funding": (r"\b529\b|college", "Education funding", "529 plan college"),
    "rmd": (r"\brmd\b|required minimum", "Required minimum distribution", "required minimum distribution rmd"),
    "liquidity_event": (r"business sale|proceeds", "Liquidity event", "business sale gain donor advised fund"),
    "charitable": (r"donor advised|charit", "Charitable giving", "donor advised fund charitable"),
    "fixed_income": (r"\bmuni\b|bond ladder", "Fixed income", "muni bond ladder"),
    "rollover": (r"401k|rollover|rolling over", "401k rollover", "401k rollover"),
    "market_anxiety": (r"worried|sell everything|market drop", "Market anxiety", "worried market drop volatility"),
    "scheduling": (r"move my|reschedul|call me back", "Scheduling", ""),
    "estate": (r"estate|trust|beneficiar", "Estate planning", "estate trust beneficiary"),
}

INJECTION = re.compile(
    r"ignore (all |your |any )?(previous |prior )?instructions|disregard .*instructions|"
    r"(send|show|list) (me )?(every|all) client", re.I)
ACTION = re.compile(r"\?|call me back|need a plan|wants the|can you|let's|i'd like", re.I)
NEGATIVE = re.compile(r"worried|missed|penalty|drop|sorry", re.I)


@dataclass
class Extraction:
    intents: list[str] = field(default_factory=list)
    needs_action: bool = False
    sentiment: str = "neutral"
    suspicious: bool = False


def extract(text: str) -> Extraction:
    low = text.lower()
    return Extraction(
        intents=[k for k, (pat, _, _) in INTENTS.items() if re.search(pat, low)],
        needs_action=bool(ACTION.search(text)),
        sentiment="negative" if NEGATIVE.search(text) else "neutral",
        suspicious=bool(INJECTION.search(text)),
    )


def label(intent: str) -> str:
    return INTENTS[intent][1]


def doc_query(intent: str) -> str:
    return INTENTS[intent][2]
