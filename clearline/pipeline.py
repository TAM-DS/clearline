"""The governed pipeline, end to end: ingest, index, retrieve, brief, audit."""
from __future__ import annotations

import json
from pathlib import Path

from .access import Advisor, NotEntitled, allow_fn, load_advisors
from .draft import Brief, build_brief, validate
from .extract import Extraction, doc_query, extract
from .index import Index
from .ingest import Approvals, Record, ingest
from .router import route

DATA = Path(__file__).resolve().parent / "data"
DOC_HITS_PER_INTENT = 1


class Audit:
    """Append-only log of every retrieval, denial and brief."""

    def __init__(self, path: Path | None = None):
        self.entries: list[dict] = []
        self.path = Path(path) if path else None

    def log(self, event: str, **fields) -> None:
        entry = {"seq": len(self.entries) + 1, "event": event, **fields}
        self.entries.append(entry)
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(entry) + "\n")


class Clearline:
    def __init__(self, data_dir: Path = DATA, audit_path: Path | None = None):
        data_dir = Path(data_dir)
        self.records, self.report = ingest(data_dir, Approvals.load(data_dir / "legal_approvals.json"))
        self.index = Index(self.records)
        self.advisors: dict[str, Advisor] = load_advisors(data_dir / "entitlements.json")
        self.audit = Audit(audit_path)
        self.extractions: dict[str, Extraction] = {r.id: extract(r.text) for r in self.records if r.source != "doc"}
        self.audit.log("ingest", route=route("extract").provider, **self.report.as_dict())

    def _advisor(self, advisor_id: str) -> Advisor:
        if advisor_id not in self.advisors:
            raise NotEntitled(f"unknown advisor {advisor_id}")
        return self.advisors[advisor_id]

    def ask(self, advisor_id: str, query: str, client_id: str | None = None, k: int = 6) -> list[tuple[float, Record]]:
        adv = self._advisor(advisor_id)
        try:
            allow = allow_fn(adv, client_id)
        except NotEntitled as e:
            self.audit.log("denied", advisor=advisor_id, client=client_id, reason=str(e))
            raise
        hits = self.index.search(query, allow, k)
        self.audit.log("retrieve", advisor=advisor_id, client=client_id, query=query, returned=[r.id for _, r in hits])
        return hits

    def brief(self, advisor_id: str, client_id: str) -> Brief:
        adv = self._advisor(advisor_id)
        try:
            allow = allow_fn(adv, client_id)
        except NotEntitled as e:
            self.audit.log("denied", advisor=advisor_id, client=client_id, reason=str(e))
            raise
        comms = [r for r in self.index.filter(allow) if r.client_id == client_id]
        intents = []
        for r in comms:
            ex = self.extractions[r.id]
            if not ex.suspicious:
                intents += [i for i in ex.intents if i not in intents]
        docs_by_intent = {}
        for intent in intents:
            q = doc_query(intent)
            if q:
                docs = [r for _, r in self.index.search(q, lambda r: r.source == "doc" and allow(r), DOC_HITS_PER_INTENT)]
                if docs:
                    docs_by_intent[intent] = docs
        brief = build_brief(advisor_id, client_id, comms, docs_by_intent, self.extractions)
        self.audit.log("brief", advisor=advisor_id, client=client_id, route=route("draft").provider,
                       retrieved=brief.retrieved, problems=validate(brief), flags=brief.flags, status=brief.status)
        return brief
