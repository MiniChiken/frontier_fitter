"""Exact fit optimizer via integer programming (scipy HiGHS).

Formulates module placement as a set-packing ILP solved across the whole ship
at once, so cell-overlap, per-module caps, and the global powergrid budget are
all hard constraints. Scales to large boards where naive backtracking explodes.

Decision vars: x_p in {0,1}, one per candidate placement p = (module, part,
orientation, anchor) whose absolute cells all lie inside the part.

  maximize   sum_p value_p * x_p
  s.t.       for every cell c:        sum_{p covers c} x_p <= 1     (no overlap)
             for every capped mod m:  sum_{p of m} x_p     <= cap_m
             powergrid:               sum_p pg_p * x_p      <= PG_total
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import csr_matrix

from .models import Fit, Module, Placement, Ship, orientations


def _candidate_placements(ship: Ship, modules: list[Module], values: dict[str, float]):
    """Yield (module_id, part_id, abs_cells, value, pg_usage, pg_output) per placement."""
    placements = []
    for part in ship.parts:
        free = part.cells
        if not free:
            continue
        max_r = max(r for r, _ in free)
        max_c = max(c for _, c in free)
        for m in modules:
            if not m.occupies_grid or not part.accepts(m.category):
                continue
            val = values.get(m.id, 0.0)
            for orient in orientations(m.shape, m.rotations_allowed):
                for ar in range(max_r + 1):
                    for ac in range(max_c + 1):
                        abs_cells = frozenset((r + ar, c + ac) for r, c in orient)
                        if abs_cells <= free:
                            placements.append(
                                (m.id, part.id, abs_cells, val,
                                 m.powergrid_usage_mw, m.powergrid_output_mw)
                            )
    return placements


def solve_ship(
    ship: Ship,
    modules: dict[str, Module],
    values: dict[str, float],
    max_per_module: dict[str, int] | None = None,
    min_per_module: dict[str, int] | None = None,
    time_limit: float = 30.0,
) -> tuple[float, list[Placement]]:
    placeable = [m for m in modules.values() if m.occupies_grid and not m.is_child]
    cands = _candidate_placements(ship, placeable, values)
    if not cands:
        return 0.0, []

    n = len(cands)
    obj = np.array([-c[3] for c in cands])  # minimize negative value

    # --- cell-overlap constraints (one row per occupied cell) ---
    cell_index: dict[tuple[str, int, int], int] = {}
    rows, cols = [], []
    for j, (_, part_id, abs_cells, _, _, _) in enumerate(cands):
        for (r, c) in abs_cells:
            key = (part_id, r, c)
            i = cell_index.setdefault(key, len(cell_index))
            rows.append(i)
            cols.append(j)
    A_cell = csr_matrix(
        (np.ones(len(rows)), (rows, cols)), shape=(len(cell_index), n)
    )
    cons = [LinearConstraint(A_cell, ub=np.ones(len(cell_index)))]

    # --- per-module caps ---
    caps = max_per_module or {}
    if caps:
        mod_rows, mod_cols, ubs = [], [], []
        mod_index: dict[str, int] = {}
        for j, (mid, _, _, _, _, _) in enumerate(cands):
            if mid in caps:
                i = mod_index.setdefault(mid, len(mod_index))
                mod_rows.append(i)
                mod_cols.append(j)
        if mod_index:
            A_cap = csr_matrix(
                (np.ones(len(mod_rows)), (mod_rows, mod_cols)),
                shape=(len(mod_index), n),
            )
            ub_cap = np.array([caps[mid] for mid, _ in
                               sorted(mod_index.items(), key=lambda kv: kv[1])])
            cons.append(LinearConstraint(A_cap, ub=ub_cap))

    # --- per-module minimums (guaranteed placements) ---
    mins = min_per_module or {}
    if mins:
        min_rows, min_cols = [], []
        min_index: dict[str, int] = {}
        for j, (mid, _, _, _, _, _) in enumerate(cands):
            if mid in mins:
                i = min_index.setdefault(mid, len(min_index))
                min_rows.append(i)
                min_cols.append(j)
        if min_index:
            A_min = csr_matrix(
                (np.ones(len(min_rows)), (min_rows, min_cols)),
                shape=(len(min_index), n),
            )
            lb_min = np.array([mins[mid] for mid, _ in
                               sorted(min_index.items(), key=lambda kv: kv[1])])
            cons.append(LinearConstraint(A_min, lb=lb_min))

    # --- powergrid balance: consumption must not exceed generation ---
    # sum(usage_p * x_p) <= base + sum(output_p * x_p)
    # => sum((usage_p - output_p) * x_p) <= base
    net = np.array([c[4] - c[5] for c in cands])
    cons.append(LinearConstraint(net.reshape(1, -1), ub=ship.base_powergrid_mw))

    res = milp(
        c=obj,
        constraints=cons,
        integrality=np.ones(n),
        bounds=Bounds(0, 1),
        options={"time_limit": time_limit},
    )

    if not res.success or res.x is None:
        return 0.0, []

    chosen = np.where(res.x > 0.5)[0]
    placements = [
        Placement(
            module_id=cands[j][0],
            part_id=cands[j][1],
            cells=tuple(sorted(cands[j][2])),
        )
        for j in chosen
    ]
    value = sum(cands[j][3] for j in chosen)
    return value, placements
