"""Hub-to-hub fare graph and cheapest-route search (Steps 7 and 8).

Fares are edge weights, so "cheapest from A to B" is a shortest-path problem.
`cheapest` is Dijkstra with a hop limit; `k_cheapest` is Yen's K-shortest paths, so the
engine always has the next-best route ready when the best one fails validation.
"""
from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass, field

from .data import FareEdge

MAX_LEGS = 3  # VI trips rarely need more than 3 separate tickets


@dataclass(frozen=True)
class Route:
    legs: tuple[FareEdge, ...]
    total: float = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "total", round(sum(l.fare_usd for l in self.legs), 2))

    @property
    def airports(self) -> list[str]:
        return [self.legs[0].origin] + [l.dest for l in self.legs]

    @property
    def tickets(self) -> int:
        return len(self.legs)

    def __str__(self) -> str:
        return f"${self.total:g}  {' -> '.join(self.airports)}  ({' + '.join(f'{l.airline} ${l.fare_usd:g}' for l in self.legs)})"


class FareGraph:
    def __init__(self, edges: list[FareEdge]):
        self.out: dict[str, list[FareEdge]] = defaultdict(list)
        for e in edges:
            self.out[e.origin].append(e)

    def cheapest(self, src: str, dst: str, max_legs: int = MAX_LEGS,
                 banned_edges: frozenset[FareEdge] = frozenset(),
                 banned_nodes: frozenset[str] = frozenset()) -> Route | None:
        """Dijkstra over (airport, legs used) so the hop limit never hides a cheaper path."""
        pq: list[tuple[float, int, str, tuple[FareEdge, ...]]] = [(0.0, 0, src, ())]
        settled: set[tuple[str, int]] = set()
        while pq:
            cost, used, node, legs = heapq.heappop(pq)
            if node == dst and legs:
                return Route(legs)
            if (node, used) in settled or used >= max_legs:
                continue
            settled.add((node, used))
            visited = {src, *(l.dest for l in legs)}
            for e in self.out[node]:
                if e in banned_edges or e.dest in banned_nodes or e.dest in visited:
                    continue
                heapq.heappush(pq, (cost + e.fare_usd, used + 1, e.dest, legs + (e,)))
        return None

    def k_cheapest(self, src: str, dst: str, k: int = 3, max_legs: int = MAX_LEGS) -> list[Route]:
        """Yen's algorithm: the k cheapest loop-free routes, cheapest first."""
        first = self.cheapest(src, dst, max_legs)
        if not first:
            return []
        found: list[Route] = [first]
        candidates: list[tuple[float, int, Route]] = []
        seen = {first.legs}
        counter = 0
        while len(found) < k:
            prev = found[-1]
            for i in range(len(prev.legs)):
                root = prev.legs[:i]
                spur_node = prev.airports[i]
                banned_edges = frozenset(r.legs[i] for r in found if r.legs[:i] == root and len(r.legs) > i)
                banned_nodes = frozenset(prev.airports[:i])
                spur = self.cheapest(spur_node, dst, max_legs - i, banned_edges, banned_nodes)
                if spur:
                    route = Route(root + spur.legs)
                    if route.legs not in seen:
                        seen.add(route.legs)
                        counter += 1
                        heapq.heappush(candidates, (route.total, counter, route))
            if not candidates:
                break
            found.append(heapq.heappop(candidates)[2])
        return found
