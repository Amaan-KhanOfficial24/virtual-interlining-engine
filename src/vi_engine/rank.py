"""Rank and label results (Step 13): price first, then risk, then number of tickets."""
from __future__ import annotations

from dataclasses import dataclass

from .graph import Route
from .validate import Verdict

RISK_ORDER = {"OK": 0, "WARN": 1}


@dataclass
class Result:
    route: Route
    verdict: Verdict
    saving_vs_direct: float | None

    @property
    def label(self) -> str:
        parts = [f"{self.route.tickets} separate ticket{'s' if self.route.tickets > 1 else ''}"]
        if self.saving_vs_direct and self.saving_vs_direct > 0:
            parts.append(f"VI saves ${self.saving_vs_direct:g}")
        return " · ".join(parts)


def rank(routes: list[tuple[Route, Verdict]], direct_fare: float | None) -> list[Result]:
    kept = [
        Result(r, v, round(direct_fare - r.total, 2) if direct_fare is not None else None)
        for r, v in routes if v.ok
    ]
    return sorted(kept, key=lambda x: (x.route.total, RISK_ORDER[x.verdict.status], x.route.tickets))
