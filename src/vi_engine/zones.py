"""Zone pruning: decide which transit zones are worth searching (Steps 3, 4 and 6).

Instead of trying every airport in the world as a connection point, the engine maps
origin and destination to routing zones and expands only the VI-suitable, high-transit
zones on the destination's continent. GCC to Europe expands about 6 zones, never all 42.
"""
from __future__ import annotations

from .data import Zone

MIN_TRANSIT_SCORE = 6


class UnknownAirport(KeyError):
    pass


def zone_of(iata: str, zones: list[Zone]) -> Zone:
    """The routing zone an airport belongs to (first match: CAI is listed in two zones)."""
    for z in zones:
        if iata in z.airports:
            return z
    raise UnknownAirport(iata)


def candidate_transit_zones(origin: str, dest: str, zones: list[Zone], min_score: int = MIN_TRANSIT_SCORE) -> list[Zone]:
    """VI-suitable zones worth routing through, best transit score first."""
    oz, dz = zone_of(origin, zones), zone_of(dest, zones)
    picks = [
        z for z in zones
        if z.vi_suitable
        and z.transit_score >= min_score
        and z.continent == dz.continent
        and z.zone_id not in (oz.zone_id, dz.zone_id)
    ]
    return sorted(picks, key=lambda z: (-z.transit_score, z.name))
