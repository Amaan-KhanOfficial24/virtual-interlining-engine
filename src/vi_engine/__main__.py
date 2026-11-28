"""Command line demo:  python -m vi_engine AUH LHR --passport XA --layover 120"""
from __future__ import annotations

import argparse

from .data import load_clusters, load_fare_edges, load_mct, load_visa_rules, load_zones
from .graph import FareGraph
from .rank import rank
from .validate import validate
from .zones import candidate_transit_zones


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Cheapest virtual-interlining routes on the sample fare graph")
    ap.add_argument("origin")
    ap.add_argument("dest")
    ap.add_argument("-k", type=int, default=3, help="number of routes to return")
    ap.add_argument("--passport", default="XA", help="passport code for the visa check (sample codes: XA, XB, XC)")
    ap.add_argument("--layover", type=int, default=120, help="layover in minutes at every connection")
    args = ap.parse_args(argv)

    zones = load_zones()
    transit = candidate_transit_zones(args.origin, args.dest, zones)
    print(f"Transit zones searched ({len(transit)} of {len(zones)}): {', '.join(z.name for z in transit)}")

    graph = FareGraph(load_fare_edges())
    routes = graph.k_cheapest(args.origin, args.dest, k=args.k)
    if not routes:
        print("No route found on the sample graph.")
        return

    mct, visa, clusters = load_mct(), load_visa_rules(), load_clusters()
    checked = [(r, validate(r, [args.layover] * (r.tickets - 1), args.passport, mct, visa, clusters)) for r in routes]
    direct = next((r.total for r in routes if r.tickets == 1), None)

    for i, res in enumerate(rank(checked, direct), 1):
        print(f"{i}. {res.route}  [{res.verdict.status}] {res.label}")
        for reason in res.verdict.reasons:
            print(f"     - {reason}")
    for r, v in checked:
        if not v.ok:
            print(f"x  {r}  [REJECTED] {v.reasons[0]}")
    print("\nSample fares and rules only, not live pricing or visa advice.")


if __name__ == "__main__":
    main()
