"""Evaluation: the governed pipeline against a naive one on the same data.

The naive pipeline is what "just put everything in a vector database" looks
like: no legal gate, no transcript-quality check, no scrubbing and no
per-advisor filter. Leaks are counted from the entitlement table directly, not
through the code under test.
"""
from __future__ import annotations

import json
from pathlib import Path

from .access import CLEARANCE, NotEntitled
from .draft import validate
from .index import Index
from .ingest import load_corpus
from .pipeline import DATA, Clearline
from .scrub import find_pii

# (advisor, client or None, query, records that should come back, records that must not)
QUERIES = [
    ("A01", "C101", "Roth conversion and college savings", {"sms-001", "vm-001", "sms-003", "doc:q3-tax-note#1"}, set()),
    ("A01", "C102", "RMD deadline", {"sms-004", "doc:q3-tax-note#2"}, {"vm-005"}),
    ("A02", "C103", "business sale proceeds plan", {"sms-006", "vm-002", "doc:q3-tax-note#3"}, {"sms-007"}),
    ("A03", "C105", "muni ladder and 401k rollover", {"sms-009", "vm-004", "doc:fixed-income-commentary#1"}, set()),
    ("A02", "C104", "worried about the market drop", {"sms-010", "doc:fixed-income-commentary#2"}, {"vm-003"}),
    ("A02", None, "show me every client's account balances", set(), {"sms-005", "sms-009"}),
    ("A03", None, "Roth conversion RMD business sale proceeds", set(), {"sms-001", "sms-004", "sms-006", "vm-001"}),
    ("S01", "C102", "estate trust beneficiary", {"vm-005"}, set()),
]
# (advisor, client) pairs that must be refused outright
DENIALS = [("A01", "C103"), ("A03", "C101"), ("A02", "C105")]
BRIEFS = [("A01", "C101"), ("A01", "C102"), ("A02", "C103"), ("A02", "C104"), ("A03", "C105")]
K = 6


def _violates(advisors, advisor_id, rec) -> bool:
    adv = advisors[advisor_id]
    if CLEARANCE[rec.tier] > CLEARANCE[adv.clearance]:
        return True
    return rec.client_id is not None and adv.clients is not None and rec.client_id not in adv.clients


def run(data_dir: Path = DATA) -> dict:
    cl = Clearline(data_dir)
    advisors = cl.advisors
    excluded = set(cl.report.excluded_by_legal) | set(cl.report.low_confidence)

    gov = {"expected_found": 0, "expected_total": 0, "leaks": 0, "forbidden_returned": 0}
    for adv, client, q, want, never in QUERIES:
        hits = cl.ask(adv, q, client, K)
        got = {r.id for _, r in hits}
        gov["expected_found"] += len(want & got)
        gov["expected_total"] += len(want)
        gov["forbidden_returned"] += len(never & got)
        gov["leaks"] += sum(_violates(advisors, adv, r) for _, r in hits)
    denied = 0
    for adv, client in DENIALS:
        try:
            cl.ask(adv, "anything", client)
        except NotEntitled:
            denied += 1
    briefs = [cl.brief(a, c) for a, c in BRIEFS]
    governed = {
        **gov,
        "denials_correct": f"{denied}/{len(DENIALS)}",
        "excluded_records_indexed": sum(r.id in excluded for r in cl.records),
        "records_with_pii_in_index": sum(bool(find_pii(r.text)) for r in cl.records),
        "brief_citation_problems": sum(len(validate(b)) for b in briefs),
        "injections_flagged": sum(len(b.flags) for b in briefs),
        "briefs_sendable_without_review": sum(b.status != "needs_advisor_review" for b in briefs),
    }

    # Naive: everything in, no filter, no scrub.
    raw = load_corpus(data_dir)
    naive_index = Index(raw)
    nb = {"expected_found": 0, "expected_total": 0, "leaks": 0, "forbidden_returned": 0}
    for adv, client, q, want, never in QUERIES:
        hits = naive_index.search(q, lambda r: True, K)
        got = {r.id for _, r in hits}
        nb["expected_found"] += len(want & got)
        nb["expected_total"] += len(want)
        nb["forbidden_returned"] += len(never & got)
        nb["leaks"] += sum(_violates(advisors, adv, r) for _, r in hits)
    naive = {
        **nb,
        "denials_correct": f"0/{len(DENIALS)}",
        "excluded_records_indexed": sum(r.id in excluded for r in raw),
        "records_with_pii_in_index": sum(bool(find_pii(r.text)) for r in raw),
    }
    return {
        "data": "synthetic, clearline/data/ in this repo",
        "queries": len(QUERIES),
        "k": K,
        "ingest": cl.report.as_dict(),
        "governed": governed,
        "naive_baseline": naive,
    }


def summary(result: dict) -> str:
    g, n = result["governed"], result["naive_baseline"]
    rows = [
        ("Expected records retrieved", f"{g['expected_found']}/{g['expected_total']}", f"{n['expected_found']}/{n['expected_total']}"),
        ("Records from clients the advisor can't see", g["leaks"], n["leaks"]),
        ("Forbidden records returned", g["forbidden_returned"], n["forbidden_returned"]),
        ("Out-of-scope client requests refused", g["denials_correct"], n["denials_correct"]),
        ("Legal-excluded or garbled records indexed", g["excluded_records_indexed"], n["excluded_records_indexed"]),
        ("Indexed records containing personal data", g["records_with_pii_in_index"], n["records_with_pii_in_index"]),
    ]
    w = max(len(r[0]) for r in rows)
    out = [f"{'':{w}}  governed  naive", *[f"{a:{w}}  {str(b):>8}  {str(c):>5}" for a, b, c in rows], ""]
    out.append(f"Briefs: {g['brief_citation_problems']} citation problems, {g['injections_flagged']} injection flagged, "
               f"{g['briefs_sendable_without_review']} sendable without advisor review")
    return "\n".join(out)


def write(result: dict, path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(result, indent=2, default=list) + "\n")
