"""A small local vector index (TF-IDF, cosine) standing in for Pinecone.

The one property that matters here is the same one the production system
relied on: the metadata filter is applied *before* scoring, so a record an
advisor may not see is never a candidate, never ranked and never returned.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Callable

from .ingest import Record

TOKEN = re.compile(r"[a-z0-9]+")
STOP = set("a an and are as at be before but by can do for from has have i if in into is it its my of on or "
           "so that the their them then there this to up we what when with you your me about".split())


def tokens(text: str) -> list[str]:
    out = []
    for w in TOKEN.findall(text.lower()):
        if w in STOP:
            continue
        if len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        out.append(w)
    return out


class Index:
    def __init__(self, records: list[Record]):
        self.records = list(records)
        docs = [Counter(tokens(r.text)) for r in self.records]
        df = Counter(t for d in docs for t in d)
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vectors = []
        for d in docs:
            vec = {t: (1 + math.log(c)) * self.idf[t] for t, c in d.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.vectors.append({t: v / norm for t, v in vec.items()})

    def _embed(self, text: str) -> dict[str, float]:
        c = Counter(tokens(text))
        vec = {t: (1 + math.log(k)) * self.idf[t] for t, k in c.items() if t in self.idf}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def search(self, query: str, allow: Callable[[Record], bool], k: int = 6) -> list[tuple[float, Record]]:
        q = self._embed(query)
        scored = []
        for rec, vec in zip(self.records, self.vectors):
            if not allow(rec):  # pre-filter: never scored
                continue
            score = sum(w * vec.get(t, 0.0) for t, w in q.items())
            if score > 0:
                scored.append((round(score, 4), rec))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        return scored[:k]

    def filter(self, allow: Callable[[Record], bool]) -> list[Record]:
        return [r for r in self.records if allow(r)]
