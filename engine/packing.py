"""2D polyomino packing solver for a single ship part.

Given a part's fittable cells and a library of placeable modules (each with a
per-unit 'value' for the chosen role), find the placement of modules that
maximizes total value without overlap. Modules may be reused unless capped.

Approach: branch-and-bound DFS. At each step pick the lowest-index empty cell
(reading order) and either (a) cover it with some module/orientation that fits,
or (b) permanently leave it empty. An admissible upper bound (remaining empty
cells x best value-per-cell) prunes hopeless branches. Boards here are small
(tens of cells), so this returns the exact optimum quickly.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Cell, Module, Part, orientations


@dataclass
class PlaceOption:
    module_id: str
    value: float
    size: int
    cells: frozenset[Cell]  # absolute cells on the part


def _placements_covering(
    cell: Cell,
    options_by_anchor: dict[Cell, list[PlaceOption]],
) -> list[PlaceOption]:
    return options_by_anchor.get(cell, [])


def build_options(
    part: Part,
    modules: list[Module],
    values: dict[str, float],
) -> dict[Cell, list[PlaceOption]]:
    """Precompute every legal placement, indexed by the FIRST cell it covers.

    Indexing by the first (reading-order) cell lets the DFS, when it focuses on
    the lowest empty cell, only consider placements that start there.
    """
    free = part.cells
    by_first: dict[Cell, list[PlaceOption]] = {}
    for m in modules:
        if not m.occupies_grid or not part.accepts(m.category):
            continue
        val = values.get(m.id, 0.0)
        for orient in orientations(m.shape, m.rotations_allowed):
            max_r = max(r for r, _ in part.cells)
            max_c = max(c for _, c in part.cells)
            for ar in range(max_r + 1):
                for ac in range(max_c + 1):
                    abs_cells = frozenset((r + ar, c + ac) for r, c in orient)
                    if abs_cells <= free:
                        first = min(abs_cells)
                        by_first.setdefault(first, []).append(
                            PlaceOption(m.id, val, len(abs_cells), abs_cells)
                        )
    return by_first


def solve_part(
    part: Part,
    modules: list[Module],
    values: dict[str, float],
    max_per_module: dict[str, int] | None = None,
) -> tuple[float, list[tuple[str, frozenset[Cell]]]]:
    """Return (best_value, [(module_id, cells), ...]) for one part."""
    options = build_options(part, modules, values)
    cells_order = sorted(part.cells)
    best_unit_value = max((v for v in values.values()), default=0.0)
    cap = max_per_module or {}

    best: dict = {"value": 0.0, "placements": []}

    def dfs(idx: int, occupied: frozenset[Cell], value: float,
            counts: dict[str, int], chosen: list):
        # Advance to next empty, fittable cell in reading order.
        while idx < len(cells_order) and cells_order[idx] in occupied:
            idx += 1
        if idx >= len(cells_order):
            if value > best["value"]:
                best["value"] = value
                best["placements"] = list(chosen)
            return

        remaining = len(cells_order) - idx - len(
            [c for c in cells_order[idx:] if c in occupied]
        )
        # Admissible bound: every remaining cell at best filled with best unit value.
        if value + remaining * best_unit_value <= best["value"]:
            return

        cell = cells_order[idx]

        # Option A: cover this cell with a module placement starting here.
        for opt in options.get(cell, []):
            if opt.cells & occupied:
                continue
            if cap and counts.get(opt.module_id, 0) >= cap.get(opt.module_id, 1 << 30):
                continue
            counts[opt.module_id] = counts.get(opt.module_id, 0) + 1
            chosen.append((opt.module_id, opt.cells))
            dfs(idx + 1, occupied | opt.cells, value + opt.value, counts, chosen)
            chosen.pop()
            counts[opt.module_id] -= 1

        # Option B: leave this cell empty.
        dfs(idx + 1, occupied | {cell}, value, counts, chosen)

    dfs(0, frozenset(), 0.0, {}, [])
    return best["value"], best["placements"]
