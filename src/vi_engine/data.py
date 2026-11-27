"""Load the static master data (Layer 1) from the CSV files in data/."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Zone:
    zone_id: str
    name: str
    continent: str
    hub_airport: str
    transit_score: int
    cache_ttl_min: int
    vi_suitable: bool
    airports: tuple[str, ...]


@dataclass(frozen=True)
class FareEdge:
    origin: str
    dest: str
    airline: str
    fare_usd: float


def _rows(name: str, data_dir: Path | None = None) -> list[dict[str, str]]:
    with open((data_dir or DATA_DIR) / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_zones(data_dir: Path | None = None) -> list[Zone]:
    return [
        Zone(
            zone_id=r["zone_id"],
            name=r["name"],
            continent=r["continent"],
            hub_airport=r["hub_airport"],
            transit_score=int(r["transit_score"]),
            cache_ttl_min=int(r["cache_ttl_min"]),
            vi_suitable=r["vi_suitable"] == "true",
            airports=tuple(r["airports"].split()),
        )
        for r in _rows("zones.csv", data_dir)
    ]


def load_fare_edges(data_dir: Path | None = None) -> list[FareEdge]:
    return [
        FareEdge(r["origin"], r["dest"], r["airline"], float(r["fare_usd"]))
        for r in _rows("fare_edges.csv", data_dir)
    ]


def load_mct(data_dir: Path | None = None) -> dict[str, dict[str, int]]:
    return {
        r["iata"]: {"mct_min": int(r["mct_min"]), "vi_buffer_min": int(r["vi_buffer_min"])}
        for r in _rows("mct_rules.csv", data_dir)
    }


def load_clusters(data_dir: Path | None = None) -> dict[frozenset[str], int]:
    return {
        frozenset((r["airport_a"], r["airport_b"])): int(r["min_transfer_min"])
        for r in _rows("airport_clusters.csv", data_dir)
    }


def load_visa_rules(data_dir: Path | None = None) -> dict[tuple[str, str], str]:
    return {(r["passport_iso"], r["transit_iata"]): r["action"] for r in _rows("visa_transit_rules.csv", data_dir)}
