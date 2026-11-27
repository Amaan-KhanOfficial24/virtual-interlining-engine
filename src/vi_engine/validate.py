"""Safety checks for separate-ticket itineraries (Steps 9 and 10).

A cheap route the passenger cannot actually fly is worse than no route. Every connection
needs the airport MCT plus a self-transfer buffer, cross-airport changes need far longer,
and a transit visa BLOCK removes the route. Missing rule data is never guessed: the route
is kept but flagged for a manual check, with the reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .graph import Route


@dataclass
class Verdict:
    status: str  # OK | WARN | REJECT
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status != "REJECT"


def validate(route: Route, layovers_min: list[int], passport: str,
             mct: dict[str, dict[str, int]], visa_rules: dict[tuple[str, str], str],
             clusters: dict[frozenset[str], int] | None = None,
             arrival_airports: list[str] | None = None) -> Verdict:
    """layovers_min[i] is the time between leg i arriving and leg i+1 departing.

    arrival_airports[i] lets a caller say leg i actually arrived at a different airport in
    the same city (arrive IST, depart SAW), which triggers the cross-airport minimum.
    """
    if len(layovers_min) != route.tickets - 1:
        raise ValueError("need one layover per connection")
    clusters = clusters or {}
    warns: list[str] = []
    for i, layover in enumerate(layovers_min):
        depart_from = route.legs[i + 1].origin
        arrived_at = arrival_airports[i] if arrival_airports else route.legs[i].dest
        if arrived_at != depart_from:
            need = clusters.get(frozenset((arrived_at, depart_from)))
            if need is None:
                return Verdict("REJECT", [f"no transfer rule for {arrived_at}->{depart_from}"])
            if layover < need:
                return Verdict("REJECT", [f"cross-airport transfer {arrived_at}->{depart_from} needs {need} min, has {layover}"])
        else:
            rule = mct.get(depart_from)
            if rule is None:
                warns.append(f"no MCT data for {depart_from}: check the connection manually")
            else:
                need = rule["mct_min"] + rule["vi_buffer_min"]
                if layover < need:
                    return Verdict("REJECT", [f"connection too short at {depart_from}: needs {need} min (MCT + self-transfer buffer), has {layover}"])
        action = visa_rules.get((passport, depart_from), "UNKNOWN")
        if action == "BLOCK":
            return Verdict("REJECT", [f"transit visa required at {depart_from}"])
        if action == "WARN":
            warns.append(f"transit visa may be needed at {depart_from}")
        elif action == "UNKNOWN":
            warns.append(f"no visa rule for {passport} at {depart_from}: check manually")
    return Verdict("WARN" if warns else "OK", warns)
