"""Load ships.json / modules.json into engine models."""
from __future__ import annotations

import json
from pathlib import Path

from .models import Module, Part, Ship

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_modules(path: Path | None = None) -> dict[str, Module]:
    path = path or DATA_DIR / "modules.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, Module] = {}
    for m in raw["modules"]:
        shape = tuple((r, c) for r, c in m.get("shape", []))
        children = tuple(
            (ch["child_id"], ch["count"]) for ch in m.get("unlocks_children", [])
        )
        out[m["id"]] = Module(
            id=m["id"],
            name=m["name"],
            category=m["category"],
            shape=shape,
            rotations_allowed=m.get("rotations_allowed", True),
            powergrid_usage_mw=m.get("powergrid_usage_mw", 0.1) or 0.0,
            powergrid_output_mw=m.get("powergrid_output_mw", 0.0) or 0.0,
            is_parent=m.get("is_parent", False),
            is_child=m.get("is_child", False),
            occupies_grid=m.get("occupies_grid", True),
            unlocks_children=children,
            stats=m.get("stats", {}),
        )
    return out


def load_ships(path: Path | None = None) -> dict[str, Ship]:
    path = path or DATA_DIR / "ships.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, Ship] = {}
    for s in raw["ships"]:
        parts = [
            Part(
                id=p["id"],
                name=p["name"],
                grid=p["grid"],
                accepts_categories=tuple(p.get("accepts_categories", ["any"])),
            )
            for p in s["parts"]
        ]
        out[s["id"]] = Ship(
            id=s["id"],
            name=s["name"],
            powergrid_total_mw=s["powergrid_total_mw"],
            base_powergrid_mw=s.get("base_powergrid_mw", 0.0),
            parts=parts,
            structure=s.get("structure", {}),
            propulsion=s.get("propulsion", {}),
            fuel_energy=s.get("fuel_energy", {}),
        )
    return out
