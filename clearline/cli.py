"""Command line: clearline demo | brief | ask | eval | ingest."""
from __future__ import annotations

import argparse
import json
import sys

from . import evaluate
from .access import NotEntitled
from .draft import render
from .pipeline import Clearline
from .router import ROUTES


def _rule(title: str) -> None:
    print(f"\n== {title} " + "=" * max(0, 60 - len(title)))


def demo(_args) -> int:
    cl = Clearline()
    r = cl.report
    _rule("1. Ingest: legal gate, transcript check, scrub, tag")
    print(f"Loaded {r.loaded} records; indexed {len(r.indexed)}.")
    for rid, why in r.excluded_by_legal.items():
        print(f"  excluded by legal   {rid}: {why}")
    for rid in r.low_confidence:
        print(f"  dropped             {rid}: voicemail transcript below confidence threshold")
    print(f"  personal data redacted before embedding: {r.pii_redactions} items")

    _rule("2. Model routing")
    for route in ROUTES.values():
        print(f"  {route.task:<11} -> {route.provider:<9} {route.kind}")

    _rule("3. Pre-call brief: Morgan (A01) for client C101")
    print(render(cl.brief("A01", "C101")))

    _rule("4. Prompt injection in a client text")
    print(render(cl.brief("A01", "C102")))

    _rule("5. Asking about another advisor's client")
    try:
        cl.brief("A01", "C103")
    except NotEntitled as e:
        print(f"  refused: {e}")

    _rule("6. Restricted record")
    a01 = [r.id for _, r in cl.ask("A01", "estate trust beneficiary", "C102")]
    s01 = [r.id for _, r in cl.ask("S01", "estate trust beneficiary", "C102")]
    print(f"  advisor A01 sees:    {a01 or 'nothing'}")
    print(f"  supervisor S01 sees: {s01}")

    _rule("7. Approval")
    b = cl.brief("A01", "C101")
    print(f"  status: {b.status}")
    b.approve("A01")
    print(f"  after Morgan approves: {b.status}. Sending stays with Morgan; the system has no send step.")
    print(f"\nAudit log: {len(cl.audit.entries)} entries.")
    return 0


def brief(args) -> int:
    try:
        print(render(Clearline().brief(args.advisor, args.client)))
    except NotEntitled as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


def ask(args) -> int:
    try:
        hits = Clearline().ask(args.advisor, args.query, args.client, args.k)
    except NotEntitled as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    for score, r in hits:
        print(f"{score:.3f}  {r.id:<30} {r.text[:80]}")
    return 0


def eval_(args) -> int:
    result = evaluate.run()
    print(evaluate.summary(result))
    if args.out:
        evaluate.write(result, args.out)
        print(f"\nWrote {args.out}")
    return 0


def ingest(_args) -> int:
    print(json.dumps(Clearline().report.as_dict(), indent=2))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="clearline", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="walk through the whole pipeline").set_defaults(fn=demo)
    b = sub.add_parser("brief", help="pre-call brief for one client")
    b.add_argument("--advisor", required=True)
    b.add_argument("--client", required=True)
    b.set_defaults(fn=brief)
    a = sub.add_parser("ask", help="search what one advisor may see")
    a.add_argument("query")
    a.add_argument("--advisor", required=True)
    a.add_argument("--client")
    a.add_argument("-k", type=int, default=6)
    a.set_defaults(fn=ask)
    e = sub.add_parser("eval", help="governed pipeline vs. naive baseline")
    e.add_argument("--out")
    e.set_defaults(fn=eval_)
    sub.add_parser("ingest", help="ingest report").set_defaults(fn=ingest)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
