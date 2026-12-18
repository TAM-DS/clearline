"""Ingest: load texts, voicemail transcripts and documents, then gate, scrub and tag.

Order matters. A record is checked against legal's approvals first, then
dropped if its transcript is unreliable, then scrubbed of personal data, and
only then tagged. Nothing reaches the index without passing all four.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .scrub import scrub

MIN_CONFIDENCE = 0.5  # voicemail transcripts below this are too garbled to trust


@dataclass
class Record:
    id: str
    source: str  # "sms" | "voicemail" | "doc"
    text: str
    client_id: str | None = None
    advisor_id: str | None = None
    ts: str = ""
    tier: str = "client"  # "public" | "client" | "restricted"
    meta: dict = field(default_factory=dict)

    @property
    def approval_key(self) -> str:
        return self.meta.get("approval_key", self.id)


@dataclass
class Approvals:
    approved: set[str]
    excluded: dict[str, str]
    restricted: set[str]

    @classmethod
    def load(cls, path: Path) -> "Approvals":
        raw = json.loads(Path(path).read_text())
        return cls(set(raw["approved"]), dict(raw.get("excluded", {})), set(raw.get("restricted", [])))


@dataclass
class IngestReport:
    loaded: int = 0
    indexed: list[str] = field(default_factory=list)
    excluded_by_legal: dict[str, str] = field(default_factory=dict)
    not_reviewed: list[str] = field(default_factory=list)
    low_confidence: list[str] = field(default_factory=list)
    pii_redactions: int = 0

    def as_dict(self) -> dict:
        return {
            "loaded": self.loaded,
            "indexed": len(self.indexed),
            "excluded_by_legal": self.excluded_by_legal,
            "not_reviewed": self.not_reviewed,
            "low_confidence": self.low_confidence,
            "pii_redactions": self.pii_redactions,
        }


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def load_sms(path: Path) -> list[Record]:
    return [
        Record(r["id"], "sms", r["text"], r["client_id"], r["advisor_id"], r["ts"], meta={"direction": r["direction"]})
        for r in _jsonl(path)
    ]


def load_voicemails(path: Path) -> list[Record]:
    return [
        Record(r["id"], "voicemail", r["transcript"], r["client_id"], r["advisor_id"], r["ts"],
               meta={"confidence": r["confidence"]})
        for r in _jsonl(path)
    ]


def load_docs(folder: Path) -> list[Record]:
    """Split each document by section, so retrieval returns the relevant part, not the whole file."""
    out = []
    for path in sorted(Path(folder).glob("*.md")):
        text = path.read_text()
        head, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()
        meta = dict(line.split(": ", 1) for line in head.splitlines())
        sections = re.split(r"^## ", body, flags=re.M)[1:]
        for i, section in enumerate(sections, 1):
            heading, _, content = section.partition("\n")
            out.append(Record(
                f"doc:{meta['slug']}#{i}", "doc", f"{heading}. {content.strip()}", tier="public",
                meta={"approval_key": f"doc:{meta['slug']}", "title": meta["title"], "section": heading.strip()},
            ))
    return out


def load_corpus(data_dir: Path) -> list[Record]:
    data_dir = Path(data_dir)
    return load_sms(data_dir / "sms.jsonl") + load_voicemails(data_dir / "voicemails.jsonl") + load_docs(data_dir / "docs")


def ingest(data_dir: Path, approvals: Approvals) -> tuple[list[Record], IngestReport]:
    report = IngestReport()
    kept = []
    for rec in load_corpus(data_dir):
        report.loaded += 1
        key = rec.approval_key
        if key in approvals.excluded:
            report.excluded_by_legal[rec.id] = approvals.excluded[key]
            continue
        if key not in approvals.approved:  # default deny: unreviewed means not ingested
            report.not_reviewed.append(rec.id)
            continue
        if rec.source == "voicemail" and rec.meta["confidence"] < MIN_CONFIDENCE:
            report.low_confidence.append(rec.id)
            continue
        rec.text, n = scrub(rec.text)
        report.pii_redactions += n
        if key in approvals.restricted:
            rec.tier = "restricted"
        kept.append(rec)
        report.indexed.append(rec.id)
    return kept, report
