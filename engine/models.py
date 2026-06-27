"""Core data models for the EVE Frontier fitting optimizer.

Coordinates are (row, col). A module 'shape' is a list of occupied cells
relative to the shape's own top-left origin. A ship 'part' is an irregular
grid where '#' marks a fittable cell and '.' marks a hole / non-fittable cell.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


Cell = tuple[int, int]


def normalize(cells: Iterable[Cell]) -> tuple[Cell, ...]:
    """Shift a set of cells so its min row/col is 0, return sorted tuple."""
    cells = list(cells)
    min_r = min(r for r, _ in cells)
    min_c = min(c for _, c in cells)
    return tuple(sorted((r - min_r, c - min_c) for r, c in cells))


def rotate90(cells: Iterable[Cell]) -> tuple[Cell, ...]:
    """Rotate cells 90 degrees clockwise: (r, c) -> (c, -r)."""
    return normalize((c, -r) for r, c in cells)


def orientations(shape: Iterable[Cell], allow_rotation: bool) -> list[tuple[Cell, ...]]:
    """Return the unique orientations of a shape (1 or up to 4)."""
    base = normalize(shape)
    if not allow_rotation:
        return [base]
    seen: list[tuple[Cell, ...]] = []
    cur = base
    for _ in range(4):
        if cur not in seen:
            seen.append(cur)
        cur = rotate90(cur)
    return seen


@dataclass(frozen=True)
class Module:
    id: str
    name: str
    category: str
    shape: tuple[Cell, ...] = ()
    rotations_allowed: bool = True
    powergrid_usage_mw: float = 0.1
    powergrid_output_mw: float = 0.0  # generators (Capacitor, Power Generator) add to the budget
    is_parent: bool = False
    is_child: bool = False
    occupies_grid: bool = True
    unlocks_children: tuple[tuple[str, int], ...] = ()  # (child_id, count)
    stats: dict[str, float] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return len(self.shape)


@dataclass
class Part:
    """One ship part: an irregular fittable grid."""
    id: str
    name: str
    grid: list[str]                       # rows of '#'/'.'
    accepts_categories: tuple[str, ...] = ("any",)

    @property
    def cells(self) -> set[Cell]:
        out: set[Cell] = set()
        for r, row in enumerate(self.grid):
            for c, ch in enumerate(row):
                if ch == "#":
                    out.add((r, c))
        return out

    def accepts(self, category: str) -> bool:
        return "any" in self.accepts_categories or category in self.accepts_categories


@dataclass
class Ship:
    id: str
    name: str
    powergrid_total_mw: float          # legacy/reference; real budget is generated (see below)
    base_powergrid_mw: float = 0.0      # hull's innate powergrid before any generators
    parts: list[Part] = field(default_factory=list)
    structure: dict = field(default_factory=dict)
    propulsion: dict = field(default_factory=dict)
    fuel_energy: dict = field(default_factory=dict)

    @property
    def total_cells(self) -> int:
        return sum(len(p.cells) for p in self.parts)


@dataclass
class Placement:
    """A module placed on a specific part at absolute cells."""
    module_id: str
    part_id: str
    cells: tuple[Cell, ...]


@dataclass
class Fit:
    ship_id: str
    placements: list[Placement] = field(default_factory=list)

    def powergrid_used(self, modules: dict[str, Module]) -> float:
        return sum(modules[p.module_id].powergrid_usage_mw for p in self.placements)

    def powergrid_generated(self, modules: dict[str, Module], base: float = 0.0) -> float:
        return base + sum(modules[p.module_id].powergrid_output_mw for p in self.placements)

    def module_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for p in self.placements:
            counts[p.module_id] = counts.get(p.module_id, 0) + 1
        return counts
