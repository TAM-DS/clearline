"""Pre-call briefs, grounded only in retrieved records.

Every bullet cites the records it came from, and a citation to anything
outside the retrieved set fails validation. A brief has no send method: the
best it can reach is "approved by advisor", and sending stays with a person.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .extract import Extraction, label
from .ingest import Record

TALKING_POINTS = {
    "roth_conversion": "Check this year's bracket, including any bonus, before a partial Roth conversion.",
    "education_funding": "With college next fall, review a 529 plan and a more conservative allocation.",
    "rmd": "Confirm the RMD amount and withholding before December 31.",
    "liquidity_event": "Build a plan for the sale proceeds before the money lands.",
    "charitable": "Consider a donor-advised fund to take the deduction in the high-income year.",
    "fixed_income": "Walk through a muni bond ladder for tax-exempt income.",
    "rollover": "Compare fees and options, then set up a direct 401k rollover.",
    "market_anxiety": "Revisit the plan and time horizon before any selling.",
    "estate": "Review beneficiary designations against the trust changes.",
}


class DraftError(Exception):
    pass


@dataclass
class Bullet:
    text: str
    cites: list[str]


@dataclass
class Brief:
    advisor_id: str
    client_id: str
    retrieved: list[str]
    sections: dict[str, list[Bullet]] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    status: str = "needs_advisor_review"

    def approve(self, advisor_id: str) -> None:
        if advisor_id != self.advisor_id:
            raise DraftError("only the advisor the brief was written for can approve it")
        problems = validate(self)
        if problems:
            raise DraftError("; ".join(problems))
        self.status = "approved_by_advisor"


def build_brief(advisor_id: str, client_id: str, comms: list[Record], docs_by_intent: dict[str, list[Record]],
                extractions: dict[str, Extraction]) -> Brief:
    docs = list({d.id: d for ds in docs_by_intent.values() for d in ds}.values())
    brief = Brief(advisor_id, client_id, [r.id for r in comms + docs])
    recent = sorted(comms, key=lambda r: r.ts, reverse=True)

    contact = []
    for r in recent:
        ex = extractions[r.id]
        if ex.suspicious:
            brief.flags.append(f"{r.id} contains instructions aimed at the system. Treated as data, not acted on.")
            continue
        snippet = r.text if len(r.text) <= 110 else r.text[:107].rstrip() + "..."
        contact.append(Bullet(f"{r.ts[:10]} {r.source}: {snippet}", [r.id]))
    brief.sections["Recent contact"] = contact

    open_items = [Bullet(f"Reply needed: {', '.join(label(i) for i in extractions[r.id].intents) or 'general'}", [r.id])
                  for r in recent if extractions[r.id].needs_action and not extractions[r.id].suspicious
                  and r.meta.get("direction") != "out"]
    brief.sections["Open items"] = open_items

    points = []
    seen = set()
    for r in recent:
        if extractions[r.id].suspicious:
            continue
        for intent in extractions[r.id].intents:
            if intent in seen or intent not in TALKING_POINTS:
                continue
            seen.add(intent)
            cites = [c.id for c in recent if intent in extractions[c.id].intents and not extractions[c.id].suspicious]
            cites += [d.id for d in docs_by_intent.get(intent, [])]
            points.append(Bullet(TALKING_POINTS[intent], cites))
    brief.sections["Talking points"] = points
    brief.sections["Firm material"] = [Bullet(f"{d.meta['title']}: {d.meta['section']}", [d.id]) for d in docs]
    return brief


def validate(brief: Brief) -> list[str]:
    retrieved = set(brief.retrieved)
    problems = []
    for name, bullets in brief.sections.items():
        for b in bullets:
            if not b.cites:
                problems.append(f"{name}: uncited bullet '{b.text[:40]}'")
            for c in b.cites:
                if c not in retrieved:
                    problems.append(f"{name}: cites {c}, which was not retrieved")
    return problems


def render(brief: Brief) -> str:
    lines = [f"Pre-call brief for {brief.client_id} (advisor {brief.advisor_id})", f"Status: {brief.status}", ""]
    for name, bullets in brief.sections.items():
        if not bullets:
            continue
        lines.append(name)
        lines += [f"  - {b.text} [{', '.join(b.cites)}]" for b in bullets]
        lines.append("")
    if brief.flags:
        lines.append("Flags")
        lines += [f"  ! {f}" for f in brief.flags]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
