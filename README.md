# Zone-Based Virtual Interlining Flight Search Engine

[![tests](https://github.com/Amaan-KhanOfficial24/virtual-interlining-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/Amaan-KhanOfficial24/virtual-interlining-engine/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-071729?style=flat-square)

> A "Kiwi-style" cheapest-route search engine for B2B travel portals. It combines separate low-cost and full-service flights through smart transit hubs, using hierarchical airport zones and a graph search, to find fares that no single GDS itinerary will show.

**Author:** Aman Khan
**Domain:** Airline technology, GDS/NDC distribution, B2B travel portals (GCC region)
**Status:** Design, data model and prototype visuals complete. A tested Python reference core (zone pruning, Dijkstra, Yen's K-shortest paths, MCT and visa validation, ranking) is in this repo. Live provider integration is the next phase.

## Quick start

```bash
git clone https://github.com/Amaan-KhanOfficial24/virtual-interlining-engine
cd virtual-interlining-engine
PYTHONPATH=src python -m vi_engine AUH LHR     # cheapest routes on the sample graph
PYTHONPATH=src python -m vi_engine AUH LHR --passport XC --layover 90   # with MCT and visa checks
pip install pytest && pytest -q                # 14 tests from the QA plan in section 9
```

```text
Transit zones searched (6 of 42): Turkey, W. Europe core, Paris metro, Iberia, E. Europe, Italy
1. $240  AUH -> IST -> BUD -> LHR  (G9 $95 + PC $65 + W6 $80)
2. $295  AUH -> LHR  (EY $295)
```

> **Important data note.** Every fare in this document (for example `AUH→IST $95`) is an **illustrative sample** used to demonstrate the algorithm. It is not live pricing. In production, fares come from GDS/NDC/LCC APIs at search time.

---

## Table of contents

1. [What this project is and why it exists](#1-what-this-project-is-and-why-it-exists)
2. [Core concepts](#2-core-concepts-read-this-first)
3. [The architecture in one picture](#3-the-architecture-in-one-picture)
4. [Step-by-step build guide](#4-step-by-step-build-guide-what--why--how)
5. [Worked examples](#5-worked-examples-end-to-end)
6. [Data model](#6-data-model-sql--graph)
7. [Reference implementation (Python)](#7-reference-implementation-python)
8. [Repository structure](#8-repository-structure)
9. [QA and test plan](#9-qa-and-test-plan)
10. [Roadmap](#10-roadmap)
11. [Risks, limitations and legal notes](#11-risks-limitations-and-legal-notes)
12. [Appendix: the 42 routing zones](#12-appendix-the-42-routing-zones)

---

## 1. What this project is and why it exists

### The problem
A travel agent searches `AUH → CDG` in a GDS (Sabre, Amadeus, Galileo). The GDS returns itineraries that the airlines have *already agreed to sell together* (interline or codeshare agreements). It will not show cheaper trips built from **separate tickets on carriers that do not cooperate**, for example:

```
G9  SHJ → IST   (Air Arabia)
PC  IST → BGY   (Pegasus)
FR  BGY → CDG   (Ryanair)
```

Each leg is cheap because low-cost carriers (LCCs) price aggressively. Stitched together, the total can be far below the full-service direct fare. This is called **virtual interlining (VI)**.

### The goal
Build an engine that, for any origin/destination pair:
1. Decides *which* intermediate airports are worth trying (not all 10,000+).
2. Fetches live fares for only those legs.
3. Finds the cheapest valid combinations.
4. Rejects combinations that are unsafe (connection too short, visa blocked, cross-airport transfer too tight).
5. Returns ranked results in under ~3 seconds.

### Why a B2B portal benefits
- **Price advantage**: Savings against direct fares on many GCC to Europe, Asia and Africa routes.
- **Coverage gap**: A single GDS cannot see most LCC-to-LCC combinations. VI fills that gap.
- **Phased risk**: Start with one GDS (Sabre) and add LCC APIs one at a time.

---

## 2. Core concepts (read this first)

| Concept | Meaning | Why it matters here |
|---|---|---|
| **GDS** | Global Distribution System (Sabre, Amadeus, Galileo). Sells itineraries airlines have agreed to combine. | Phase 1 fare source. Blind to most LCC combos. |
| **NDC** | IATA's modern XML/JSON airline API standard. | Direct airline content, richer fares. |
| **LCC** | Low-cost carrier (Air Arabia, Pegasus, Wizz, Ryanair, AirAsia). | The cheap legs that make VI worthwhile. |
| **Virtual interlining** | Combining separate tickets into one trip. | The core product. |
| **Hub** | Airport with many connections (DXB, IST, SIN). | Transit points the engine routes through. |
| **Routing zone / bucket** | A group of nearby airports treated as one routing node. | Collapses thousands of airports into 42 nodes. |
| **MCT** | Minimum Connection Time at an airport. | Safety rule for how long a layover must be. |
| **Self-transfer** | Passenger collects bags and re-checks in between separate tickets. | Needs a bigger buffer than a normal connection. |
| **Transit visa** | Visa needed just to change planes (or leave the airport). | Can make a combination illegal for a given passport. |
| **Dijkstra / A\* / K-shortest** | Graph shortest-path algorithms. | Finds the cheapest route and the next-best alternatives. |

---

## 3. The architecture in one picture

The key insight: **you do not pre-map every airport pair.** You split the work into three layers.

```
┌─────────────────────────────────────────────────────────────┐
│ LAYER 1: PRE-BUILT (static master data, changes rarely)     │
│  Airports, airlines, zones, hub scores, MCT, visa rules,    │
│  known route network.  → Excel workbook / database          │
├─────────────────────────────────────────────────────────────┤
│ LAYER 2: PRE-COMPUTED (nightly / hourly jobs)               │
│  Top ~500 popular routes cached, zone-to-zone cheapest      │
│  hub shortcuts, fare-index trends.  → cache (Redis)         │
├─────────────────────────────────────────────────────────────┤
│ LAYER 3: LIVE AT SEARCH TIME (<3 seconds)                   │
│  User searches AUH→CDG → pick candidate hubs → fetch live   │
│  fares → run graph algorithm → validate → rank → return.    │
└─────────────────────────────────────────────────────────────┘
```

**Why three layers?** Fares change constantly but airport geography does not. Precomputing the stable parts means live search only pays for the volatile parts (fares), which is what keeps response time low and API costs bounded.

---

## 4. Step-by-step build guide (What / Why / How)

Each step below states **what** you build, **why** it is needed, **how** it connects to the previous step, and the **output** you commit to the repo.

---

### Step 1. Define scope and the user scenario

**What:** Fix the product boundary: B2B portal, GCC origins (SHJ, AUH, DXB), destinations in Europe and Asia, GDS first (Sabre), LCC APIs later.

**Why:** VI search can balloon into an unbounded problem. A narrow first corridor (GCC to Europe via Istanbul) proves value before generalising.

**How it connects:** Every later step (zones, hubs, fares) is sized to this corridor first.

**Output:** `docs/01-scope.md`.

---

### Step 2. Document the end-to-end search flow

**What:** Describe what happens from the user pressing "Search" to results rendering.

```
User input (origin, dest, date, pax, passport)
   → 1. Normalise airports (city → airport codes)
   → 2. Map to zones
   → 3. Pick candidate transit zones/hubs (pruning)
   → 4. Fetch fares in parallel (GDS / NDC / LCC)
   → 5. Build fare graph
   → 6. Run Dijkstra / A* / K-shortest paths
   → 7. Validate (MCT, visa, cross-airport, baggage)
   → 8. Rank, label risk, return
```

**Why:** This is the spine of the system. Each later step plugs into exactly one stage here.

**How it connects:** Steps 3–11 below each implement one of these stages.

**Output:** `docs/02-search-flow.md` (sections 1–10 of the original reference docs).

---

### Step 3. Build the airport hierarchy (7 levels)

**What:** Organise geography as a tree:

```
Continent → Region → Country → Zone → City/Metro → Airport → Terminal
```

**Why:** Search needs to reason at different resolutions. "Gulf" is a zone; "AUH" is an airport. Without a hierarchy you cannot prune.

**How it connects:** The hierarchy feeds Step 4 (zones are level 4) and Step 6 (hub scoring ranks airports inside zones).

**Output:** `data/continents.csv`, `regions.csv`, `countries.csv`, `airports.csv`.

---

### Step 4. Create the 42 routing zones ("buckets")

**What:** Group thousands of airports into 42 routing nodes (Gulf, Turkey, London Metro, E. Europe, SE Asia Hub, and so on). Each zone stores: its airports, primary hub, dominant LCCs, a transit-strength score (1 to 10), a cache TTL, and a VI-suitable flag. The full list is in the [appendix](#12-appendix-the-42-routing-zones).

**Why:** This is the biggest performance win. For GCC to Europe the engine evaluates only the VI-suitable, high-transit zones (about 8 to 9) instead of all 42, and never individual airports across the world.

**Pruning result:** The search space falls from roughly 10^12 raw combinations to about 75 candidate paths, a ~99.999% reduction.

**How it connects:** Zones are the nodes of the graph in Step 7 and the lookup keys for cache rules in Step 11.

**Output:** `data/zones.csv` (all 42 zones) and `src/vi_engine/zones.py` (implemented), plus the interactive zone explorer prototype.

---

### Step 5. Build the master data workbook (18 sheets)

**What:** A structured Excel workbook that is the single source of truth for static data:

| Sheet | Purpose |
|---|---|
| INDEX | Navigation |
| CONTINENTS / REGIONS / COUNTRIES | Geography, open-skies, transit-visa flags |
| ZONES | The 42 routing buckets |
| AIRPORTS | 24-column schema: hub score, delay index, VI suitability |
| AIRLINES | Type, alliance, VI compatibility |
| AIRPORT_AIRLINE_MATRIX | Which airline operates where, frequency, LCC flag |
| ROUTE_NETWORK | Avg/min/max fares, delay %, LCC competition, VI score |
| AIRPORT_CLUSTERS | Cross-airport transfer pairs (IST↔SAW, LHR↔LGW) |
| ROUTE_CORRIDORS | Intercontinental corridors |
| FARE_CACHE_RULES | Key patterns, TTL, volatility |
| SEARCH_OPTIMIZATION | Hub expansion rules, algorithm recommendation |
| MCT_RULES | Per-airport minimum connection time and VI buffer |
| HUB_SCORING | Hub tier and score breakdown |
| VISA_TRANSIT_RULES | BLOCK / WARN / ALLOW matrix |
| FARE_INTELLIGENCE | Monthly fare index (Jan–Dec) |
| GRAPH_EXPORT | Neo4j Cypher + PostgreSQL schema |

**Why:** Putting rules in data (not code) lets a product owner or analyst change a TTL, MCT or visa rule without a deploy.

**How it connects:** Each sheet maps to a table in Section 6. This workbook is what you import into the database in Step 12.

**Output:** `data/Global_Aviation_Master_Data_Intelligence.xlsx` plus CSV exports.

---

### Step 6. Score the hubs

**What:** Rank airports by how good they are as transit points. Example scores: DXB 98, LHR 96, IST 94, SIN 92, DOH 91, AMS 89, FRA 88, ICN 87. Inputs include connectivity, LCC presence, delay index, MCT friendliness and VI suitability. A dynamic weight formula adjusts the score by route type (long-haul versus short-haul).

**Why:** A good transit hub is not just a big airport. IST ranks high for VI because Pegasus and Air Arabia feed it cheaply and its rules are VI-friendly. A big airport with strict transit rules would rank lower.

**How it connects:** Hub scores decide which zones/airports are expanded first in Step 8 and act as the heuristic for A*.

**VI transit hubs ranked:** IST (best for EMEA), SIN (best for Asia), KUL (cheapest SE Asia), BUD (cheapest EU).

**Output:** `data/hub_scoring.csv`, `docs/06-hub-scoring.md`.

---

### Step 7. Build the hub-to-hub fare graph

**What:** Model the network as a directed weighted graph. Nodes are 13 key airports; edges are known cheap flights with an approximate fare and airline.

**Nodes**

| Group | Airports |
|---|---|
| Gulf origins | SHJ, AUH, DXB |
| Bridge hub | IST |
| EU LCC transit | BUD, BGY |
| EU hubs | AMS, CDG |
| London destinations | LHR, LGW, STN |
| SE Asia | SIN, KUL |

**Sample edges** (illustrative)

| Leg | Fare | Carrier |
|---|---|---|
| SHJ→IST | $85 | G9 |
| AUH→IST | $95 | G9 |
| DXB→IST | $120 | EK |
| IST→BUD | $65 | PC |
| IST→BGY | $78 | PC |
| BUD→LHR | $80 | W6 |
| BUD→CDG | $72 | W6 |
| BGY→STN | $45 | FR |
| BGY→CDG | $52 | FR |
| Direct AUH→LHR | $295 | EY |
| Direct DXB→LHR | $280 | EK |

**Why:** "Cheapest from where to where" is exactly a shortest-path problem once fares are edge weights.

**How it connects:** Step 8 runs on this graph; Step 12 replaces the sample fares with live ones.

**Output:** `data/fare_edges.csv`, `visuals/hub_fare_router.html` (interactive Dijkstra demo), `visuals/hub_fare_matrix.html` (heatmap of the cheapest fare for every hub pair).

**How to read the matrix:** Rows are origins, columns are destinations. Each cell shows the cheapest total and the transit chain ("IST→BUD" or "direct"). Green is cheap, red is expensive. Clicking a cell shows the top 3 routes with per-leg fares.

---

### Step 8. Choose and implement the pathfinding algorithms

**What:** Three algorithms, each for a job.

| Algorithm | Use | Why |
|---|---|---|
| **Dijkstra** | Cheapest path when fares are the only weight | Simple, correct on non-negative weights |
| **A\*** | Same, faster, using hub score/geographic distance as heuristic | Fewer nodes expanded |
| **K-shortest paths (Yen)** | Return top N alternatives, not just one | Users want choices and fallbacks |

A **bidirectional A\*** variant searches from origin and destination at once and meets in the middle, which cuts expansions further.

**Why:** Showing only the single cheapest route is brittle. If it fails validation (Step 10) the engine needs the next-best immediately.

**How it connects:** Input is the graph from Step 7. Output is a candidate list passed to validation.

**Output:** `src/vi_engine/graph.py`: Dijkstra with a hop limit and Yen's K-shortest paths (implemented). A\* is on the roadmap.

---

### Step 9. Add Minimum Connection Time (MCT) and VI buffers

**What:** Each airport has a standard MCT. VI itineraries use **separate tickets**, so the engine adds a buffer for baggage collection, re-check-in and security.

| Airport | MCT + VI buffer | Total |
|---|---|---|
| DXB | 90 + 60 | 150 min |
| IST | 60 + 30 | 90 min |
| SIN | 60 + 20 | 80 min |
| IST→SAW (cross-airport) | n/a | **240 min** |

**Why:** A cheap itinerary that misses the connection is worthless and creates liability. Cross-airport changes (arrive IST, depart SAW) need far longer.

**How it connects:** Validation filter after Step 8. A path whose layover is below the total is dropped or flagged high-risk.

**Output:** `data/mct_rules.csv`, `data/airport_clusters.csv`, `src/vi_engine/validate.py` (implemented). An airport with no MCT data is never guessed: the route is kept and flagged for a manual check.

---

### Step 10. Add the visa-transit rule engine

**What:** A rule table keyed by `(passport nationality, transit airport, airside/landside)` returning `BLOCK`, `WARN` or `ALLOW`.

**Why:** In VI the passenger often must **leave the airside zone** to collect bags and re-check in. That can trigger a transit or entry visa requirement that a normal through-ticket would not. Showing an itinerary a passenger cannot legally take is a serious product failure.

**How it connects:** Runs alongside MCT validation. `BLOCK` removes the path; `WARN` keeps it with a visible notice.

**Output:** `data/visa_transit_rules.csv`, `src/vi_engine/validate.py` (implemented). The sample rules use placeholder passport codes (XA, XB, XC); they are not real visa rules.

---

### Step 11. Design the fare cache strategy

**What:** Cache fare results with a TTL based on route type and volatility.

| Route type | TTL |
|---|---|
| Long-haul, popular | 6 hours |
| Medium-haul | 2 hours |
| Short-haul LCC | 15 minutes |
| Last-minute departures | No cache |

Zone-level TTLs (15 to 60 minutes) are in the zone table.

**Why:** LCC fares change fast, while long-haul full-service fares are stable. A single TTL would either serve stale prices or waste API calls.

**How it connects:** Cache sits between Step 12 (fetchers) and Step 8 (graph build). Pre-computation (Layer 2) warms it for the top ~500 routes.

**Output:** `data/fare_cache_rules.csv`, `src/cache/ttl_policy.py`.

---

### Step 12. Integrate fare sources (Sabre first)

**What:** Build provider adapters behind one interface so the engine is provider-agnostic.

```
FareProvider (interface)
 ├─ SabreProvider        ← Phase 1
 ├─ AmadeusProvider      ← later
 ├─ NdcProvider          ← later
 └─ LccProvider (Air Arabia, Pegasus, Wizz, Ryanair)  ← Phase 2–3
```

**Why:** Sabre alone covers full-service carriers. LCC APIs are needed for the cheapest legs. An adapter pattern means adding a carrier never touches the algorithm code.

**How it connects:** For each candidate leg from Step 4/6, adapters fetch live fares in parallel (async), apply the cache (Step 11) and feed edges into the graph (Step 7).

**Output:** `src/providers/*.py`, plus mocked providers for tests.

---

### Step 13. Assemble, rank and label results

**What:** For each validated path, compute total price, total duration, number of tickets, risk level, and savings versus the best direct fare.

**Why:** Users decide on price plus risk. A "VI saves $55" badge sells the value; a "2 separate tickets" notice sets honest expectations.

**How it connects:** Final stage of the flow in Step 2. Output is the API response.

**Output:** `src/vi_engine/rank.py` (implemented).

---

### Step 14. Build the visual prototypes

**What:** Three interactive visuals used to validate the idea before backend work:

1. **Zone explorer**: all 42 zones, filters (High transit, Med transit, VI hubs, LCC heavy, Gulf origin).
2. **Hub fare router**: pick origin and destination, see the Dijkstra path on a network graph with per-leg fares.
3. **Hub fare matrix**: heatmap of the cheapest fare for every hub pair.

**Why:** A visible prototype gets stakeholder buy-in and exposes data errors early.

**Output:** `visuals/` (static HTML, deployable on GitHub Pages).

---

### Step 15. Phase the delivery

| Phase | Scope |
|---|---|
| 1 | Sabre integration, zone pruning, Dijkstra on GDS fares |
| 2 | Add one LCC API (Air Arabia), MCT and visa validation |
| 3 | Add Pegasus/Wizz/Ryanair, A\*/K-shortest, caching tiers, ML fare prediction |

**Why:** Each phase ships something usable and de-risks the next.

---

## 5. Worked examples (end to end)

Using the sample fare graph.

### Example A: `AUH → LHR`

1. Zones: Gulf → London Metro. VI-suitable transit zones considered: Turkey, E. Europe, Italy.
2. Candidate hubs from scores: IST, BUD.
3. Dijkstra result:

| Rank | Route | Legs | Total |
|---|---|---|---|
| 1 | AUH→IST→BUD→LHR | $95 + $65 + $80 | **$240** |
| Direct | AUH→LHR (EY) | n/a | $295 |

**VI saves $55.** The validator checks IST layover ≥ 90 min and BUD ≥ its buffer, then passes visa checks for the passenger's passport.

### Example B: Cheapest GCC → London

`SHJ → IST (G9 $85) → BGY (PC $78) → STN (FR $45)` = **$208**.

### Example C: `SHJ → CDG`

`SHJ → IST ($85) → BGY ($78) → CDG ($52)` = **$215**.
An alternative via BUD (`$85 + $65 + $72 = $222`) is slightly more expensive and is returned as rank 2.

> **Data-consistency note.** An earlier discussion quoted a ~$620 Emirates direct fare for AUH→CDG as the comparison. The router's sample dataset uses ~$295–$310 for GCC to Paris direct. Both are plausible on different dates, but in a real build keep **one** fare source of truth and always compare VI against the live direct fare for the same date.

---

## 6. Data model (SQL + Graph)

### PostgreSQL (core tables)

```sql
CREATE TABLE zones (
  zone_id        TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  continent      TEXT,
  hub_airport    CHAR(3),
  transit_score  SMALLINT CHECK (transit_score BETWEEN 1 AND 10),
  cache_ttl_min  INT,
  vi_suitable    BOOLEAN DEFAULT FALSE,
  lcc_heavy      BOOLEAN DEFAULT FALSE
);

CREATE TABLE airports (
  iata           CHAR(3) PRIMARY KEY,
  name           TEXT,
  zone_id        TEXT REFERENCES zones(zone_id),
  country_iso    CHAR(2),
  hub_score      SMALLINT,
  delay_index    NUMERIC(4,2),
  vi_suitable    BOOLEAN
);

CREATE TABLE mct_rules (
  iata           CHAR(3) REFERENCES airports(iata),
  mct_min        INT,
  vi_buffer_min  INT,
  cross_airport_min INT,
  risk_level     TEXT
);

CREATE TABLE visa_transit_rules (
  passport_iso   CHAR(2),
  transit_iata   CHAR(3),
  airside_ok     BOOLEAN,
  action         TEXT CHECK (action IN ('ALLOW','WARN','BLOCK'))
);

CREATE TABLE fare_edges (
  origin         CHAR(3),
  dest           CHAR(3),
  airline        CHAR(2),
  fare_usd       NUMERIC(8,2),
  fetched_at     TIMESTAMPTZ,
  ttl_min        INT,
  PRIMARY KEY (origin, dest, airline, fetched_at)
);
```

### Neo4j (optional graph store)

```cypher
CREATE (:Airport {iata:'IST', hub_score:94});
CREATE (:Airport {iata:'BUD', hub_score:70});
MATCH (a:Airport {iata:'IST'}), (b:Airport {iata:'BUD'})
CREATE (a)-[:FLIES_TO {airline:'PC', fare:65}]->(b);
```

Start with PostgreSQL plus in-memory graphs. Move to Neo4j only if graph size or query patterns demand it.

---

## 7. Reference implementation (Python)

The core is in `src/vi_engine/` and runs on the sample data in `data/`. It has no dependencies beyond the Python standard library.

| Module | Step | What it does |
|---|---|---|
| `data.py` | 5 | Loads zones, fare edges, MCT, airport clusters and visa rules from CSV |
| `zones.py` | 3, 4, 6 | Maps airports to zones and picks the VI-suitable transit zones worth searching |
| `graph.py` | 7, 8 | Fare graph, Dijkstra with a hop limit, Yen's K-shortest paths |
| `validate.py` | 9, 10 | MCT plus self-transfer buffer, cross-airport minimums, BLOCK / WARN / ALLOW visa rules |
| `rank.py` | 13 | Sorts by price, then risk, then number of tickets, and labels the saving against the direct fare |

```python
from vi_engine.data import load_fare_edges, load_mct, load_visa_rules
from vi_engine.graph import FareGraph
from vi_engine.validate import validate

graph = FareGraph(load_fare_edges())
for route in graph.k_cheapest("SHJ", "CDG", k=2):
    print(route, validate(route, [120] * (route.tickets - 1), "XA", load_mct(), load_visa_rules()).status)
# $215  SHJ -> IST -> BGY -> CDG  (G9 $85 + PC $78 + FR $52)  WARN   (no MCT or visa data for BGY: check manually)
# $222  SHJ -> IST -> BUD -> CDG  (G9 $85 + PC $65 + W6 $72)  WARN
```

## 8. Repository structure

```
virtual-interlining-engine/
├── README.md
├── LICENSE
├── pyproject.toml
├── data/                        ← SAMPLE data, clearly labelled
│   ├── zones.csv                  all 42 routing zones
│   ├── fare_edges.csv             illustrative fares
│   ├── mct_rules.csv
│   ├── airport_clusters.csv
│   └── visa_transit_rules.csv     placeholder passports only
├── src/vi_engine/
│   ├── data.py  zones.py  graph.py  validate.py  rank.py
│   └── __main__.py                command-line demo
├── tests/test_engine.py         the QA plan as automated tests
└── .github/workflows/tests.yml  runs the tests on every push
```

The 18-sheet master data workbook and the three interactive visuals (zone explorer, hub fare router, hub fare matrix) were built as design prototypes and are not yet in this repository.

**Kept out of the public repo:** real API credentials, real negotiated fares and any employer-confidential portal details. Providers are mocked and all data is labelled sample data.

## 9. QA and test plan

| Area | Test |
|---|---|
| Graph | Known graph returns expected cheapest path ($240 for AUH→LHR) |
| Pruning | GCC→Europe expands ≤ 9 zones, never all 42 |
| MCT | Layover 89 min at IST (needs 90) is rejected; 90 passes |
| Cross-airport | IST→SAW with 200 min is rejected (needs 240) |
| Visa | `BLOCK` removes path; `WARN` keeps it with notice |
| Cache | Last-minute search bypasses cache; LCC short-haul expires at 15 min |
| Providers | Provider timeout degrades gracefully (other legs still returned) |
| Ranking | Results sorted by price; ties broken by risk then duration |
| Regression | Snapshot test of top-3 for 20 fixed route pairs |
| Performance | p95 search < 3 s with mocked providers at 50 concurrent users |

---

## 10. Roadmap

- [x] Search-flow, hierarchy, algorithm and architecture documentation
- [x] 18-sheet master data workbook
- [x] 42-zone explorer, hub fare router, hub fare matrix
- [ ] Load workbook into PostgreSQL
- [x] Python core (zone pruning, Dijkstra, Yen's K-shortest) with unit tests and CI
- [x] MCT, cross-airport and visa validators
- [ ] Sabre provider adapter (sandbox)
- [ ] Air Arabia provider adapter
- [ ] Redis cache with TTL policy
- [ ] REST API (FastAPI) and results UI
- [ ] A\*, bidirectional search, ML fare prediction

---

## 11. Risks, limitations and legal notes

- **Separate tickets.** If leg 1 is delayed, the airline on leg 2 owes the passenger nothing. The product must show this clearly and may offer an optional protection product.
- **Baggage.** Self-transfer means collecting and re-checking bags. Some LCCs have restrictive baggage rules.
- **Visas.** Rules change; the rule table needs an owner and a review cadence.
- **Fare accuracy.** Cached fares can be stale. Always re-price before booking.
- **Airline terms.** Some carriers restrict scraping or reselling via unofficial channels. Use official APIs and review each carrier's distribution terms.
- **Sample data.** All fares and some scores in this repo are illustrative.

---

## 12. Appendix: the 42 routing zones

Transit score is 1 to 10. TTL is the fare cache lifetime in minutes. VI means virtual interlining is viable.

### Asia and Middle East (19)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| Gulf | AUH DXB SHJ DWC RKT | DXB | 10 | 15 | Yes |
| Oman | MCT SLL | MCT | 5 | 30 | No |
| Saudi | RUH JED DMM AHB | RUH | 6 | 20 | No |
| Jordan | AMM AQJ | AMM | 5 | 30 | Yes |
| Egypt | CAI HRG SSH LXR | CAI | 5 | 30 | No |
| Levant | BEY DAM | BEY | 4 | 45 | No |
| North India | DEL ATQ JDH | DEL | 7 | 20 | Yes |
| South India | BOM BLR HYD MAA COK | BOM | 7 | 20 | Yes |
| Sri Lanka | CMB | CMB | 4 | 60 | No |
| Pakistan | KHI LHE ISB | KHI | 5 | 30 | No |
| Bangladesh | DAC CGP | DAC | 4 | 30 | No |
| SE Asia Hub | SIN KUL BKK DMK | SIN | 9 | 15 | Yes |
| Indonesia | CGK DPS SUB | CGK | 6 | 15 | Yes |
| Philippines | MNL CEB DVO | MNL | 5 | 20 | No |
| Japan | NRT HND KIX NGO | NRT | 6 | 30 | No |
| Korea | ICN GMP | ICN | 7 | 20 | Yes |
| East China | PVG SHA HGH | PVG | 5 | 30 | No |
| North China | PEK TSN | PEK | 4 | 30 | No |
| HK–Macau | HKG MFM | HKG | 7 | 20 | Yes |

### Europe (9)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| Turkey | IST SAW AYT ADB | IST | 9 | 15 | Yes |
| W. Europe core | FRA AMS BRU ZRH | FRA | 9 | 30 | Yes |
| Paris metro | CDG ORY BVA | CDG | 8 | 15 | Yes |
| London metro | LHR LGW STN LCY LTN | LHR | 9 | 15 | Yes |
| Iberia | MAD BCN LIS FAO PMI | MAD | 7 | 20 | Yes |
| Italy | FCO MXP BGY NAP CIA | FCO | 6 | 15 | Yes |
| Balkans | ATH SKP TIA PRN OHD | ATH | 5 | 20 | No |
| E. Europe | WAW BUD PRG BRQ KTW | BUD | 6 | 15 | Yes |
| Nordic | ARN CPH HEL OSL RVN | ARN | 5 | 30 | No |

### North America (4)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| N. Atlantic | JFK EWR BOS YYZ | JFK | 7 | 30 | No |
| US West Coast | LAX SFO SEA SAN | LAX | 6 | 30 | No |
| Central America | MEX GDL MTY SJO | MEX | 5 | 20 | No |
| Caribbean | MIA SJU AUA CUN | MIA | 5 | 20 | No |

### South America (3)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| Northern S. America | BOG LIM GYE UIO | BOG | 5 | 20 | No |
| Brazil | GRU GIG BSB CGH | GRU | 6 | 15 | No |
| Southern S. America | EZE SCL MVD COR | EZE | 4 | 30 | No |

### Africa (3)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| Southern Africa | JNB CPT DUR | JNB | 5 | 30 | No |
| East Africa | NBO ADD DAR EBB JRO | NBO | 5 | 30 | No |
| North Africa | CMN RAK AGA CAI ALG TUN | CMN | 5 | 20 | No |

### Oceania (4)

| Zone | Airports | Hub | Transit | TTL | VI |
|---|---|---|---|---|---|
| Australia East | SYD MEL BNE CBR | SYD | 6 | 30 | No |
| New Zealand | AKL WLG CHC ZQN | AKL | 4 | 45 | No |
| Australia West | PER BHB | PER | 4 | 30 | No |
| Pacific Islands | PPT NAN APW RAR | PPT | 3 | 60 | No |

**Zones used for GCC → Europe VI searches (high transit and VI-suitable):** Turkey, W. Europe core, Paris metro, London metro, Iberia, Italy, E. Europe, plus SE Asia Hub, Korea and HK–Macau for Asia-bound routing.
