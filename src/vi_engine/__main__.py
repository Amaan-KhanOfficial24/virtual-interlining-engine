"""Command line demo:  python -m vi_engine AUH LHR"""
from __future__ import annotations

import argparse

from .data import load_fare_edges, load_zones
from .graph import FareGraph
from .zones import candidate_transit_zones


def main() -> None:
    ap = argparse.ArgumentParser(description="Cheapest virtual-interlining routes on the sample fare graph")
    ap.add_argument("origin")
    ap.add_argument("dest")
    ap.add_argument("-k", type=int, default=3, help="number of routes to return")
    args = ap.parse_args()

    zones = load_zones()
    transit = candidate_transit_zones(args.origin, args.dest, zones)
    print(f"Transit zones searched ({len(transit)} of {len(zones)}): {', '.join(z.name for z in transit)}")

    graph = FareGraph(load_fare_edges())
    routes = graph.k_cheapest(args.origin, args.dest, k=args.k)
    if not routes:
        print("No route found on the sample graph.")
    for i, r in enumerate(routes, 1):
        print(f"{i}. {r}")
    print("\nSample fares only, not live pricing.")


if __name__ == "__main__":
    main()
