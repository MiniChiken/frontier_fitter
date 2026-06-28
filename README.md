# EVE Frontier — Ship Fitting Optimizer

A local web tool for optimizing module layouts on EVE Frontier ships. Given a role (combat, mining, tank, speed, explore, cargo), it finds the best possible arrangement of modules within the ship's physical grid constraints using an exact integer programming solver.

## How it works

EVE Frontier ships are built from parts — each part is an irregular grid of fittable cells. Modules are polyomino shapes that must fit inside a single part without overlapping. The optimizer solves this as an ILP (integer linear program) across the entire ship at once, respecting:

- **Space** — module shapes must fit within each part's cell grid
- **Powergrid** — total consumption can't exceed what fitted Capacitors and Power Generators produce
- **Per-module caps** — editable in the UI per role
- **Prefit rules** — hard engine-level constraints regardless of UI settings:
  - ≤ 2 Hull Repairers
  - ≤ 1 Command Pod
  - ≤ 1 Passive Gravity Scanner (and always ≥ 1 on every fit)
  - Combat fits never include Mini Printers or Material Processors

## Roles

| Role | Focus |
|---|---|
| **Combat** | Weapon Receivers + Hull Repairers + Propulsion |
| **Mining** | Material Processors + Cargo + Mini Printers + 1 weapon mount |
| **Tank** | Hull Repairers + Command Pod + Propulsion |
| **Speed** | Propulsion Engines + Leap Drives + Fuel |
| **Explore** | Gravity Scanner + Fuel + Cargo + Propulsion |
| **Cargo** | Maximum Cargo Containers with a small fuel reserve |

Each role also guarantees a minimum set of essential modules (propulsion, scanner, etc.) via hard ILP constraints — the solver cannot produce a fit without them.

## Running

Requires Python 3.11+ with `scipy` and `numpy`.

```bash
pip install scipy numpy
python server.py
```

Then open **http://localhost:8000**.

No Node.js, no npm, no build step — the server is pure Python stdlib.

## UI

- **OPTIMIZER** — select a role, adjust per-module caps, hit Optimize. The ship renders with colored polyomino placements; hover a module for full stats. A Ship Statistics panel summarizes totals (cargo m³, fuel m³, HP/s repair, capacitor GJ, warp fuel %, etc.).
- **MODULE SHAPES** — click-to-paint editor for each module's polyomino footprint. Changes save immediately and feed the next optimize.
- **SHIP GRID** — click-to-toggle editor for each ship part's fittable cell layout, with a margin buffer for extending parts.

## Data

Game data is manually captured from in-game screenshots — no public Cycle 6 dataset exists yet. Module shapes and stats live in `data/modules.json`; part grids in `data/ships.json`. Both are editable via the UI editors.

Current ship: **Creation #39-TM81** (9 parts, 478 cells).

## Project structure

```
engine/
  models.py      — Ship, Part, Module, Fit dataclasses
  ilp.py         — ILP solver (scipy HiGHS); handles overlap, caps, powergrid, minimums
  optimizer.py   — Role profiles, caps, minimums, exclusions; calls the solver
  loader.py      — Loads ships.json and modules.json
server.py        — Zero-dependency stdlib HTTP server (no Flask)
web/
  index.html
  app.js         — Canvas rendering, role/cap UI, stats panel, shape/grid editors
  style.css
data/
  ships.json     — Part grids for Creation #39-TM81
  modules.json   — Module shapes, stats, powergrid values
```
