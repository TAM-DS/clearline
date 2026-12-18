"""Per-advisor access. Built from the entitlement table, never from the question.

Nothing a user types can widen what they see: the filter is decided before
the query text is even looked at.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .ingest import Record

CLEARANCE = {"public": 0, "client": 1, "restricted": 2}


class NotEntitled(Exception):
    pass


@dataclass(frozen=True)
class Advisor:
    id: str
    name: str
    clients: frozenset[str] | None  # None means every client (supervisor)
    clearance: str

    def may_see_client(self, client_id: str) -> bool:
        return self.clients is None or client_id in self.clients


def load_advisors(path: Path) -> dict[str, Advisor]:
    raw = json.loads(Path(path).read_text())
    out = {}
    for a in raw["advisors"]:
        clients = None if a["clients"] == "*" else frozenset(a["clients"])
        out[a["id"]] = Advisor(a["id"], a["name"], clients, a["clearance"])
    return out


def allow_fn(advisor: Advisor, client_id: str | None = None) -> Callable[[Record], bool]:
    if client_id is not None and not advisor.may_see_client(client_id):
        raise NotEntitled(f"{advisor.id} is not entitled to {client_id}")

    def allow(rec: Record) -> bool:
        if CLEARANCE[rec.tier] > CLEARANCE[advisor.clearance]:
            return False
        if rec.client_id is None:  # firm-wide material
            return True
        if not advisor.may_see_client(rec.client_id):
            return False
        return client_id is None or rec.client_id == client_id

    return allow
