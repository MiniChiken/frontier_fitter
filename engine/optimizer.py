"""Role-based fit optimizer.

A 'role' assigns a value weight to each module. The optimizer packs each ship
part independently to maximize total role-value (modules can't span parts),
then enforces the global powergrid cap by trimming the lowest-value placements
if the fit somehow exceeds it (rare at 0.1 MW/module).
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Fit, Module, Placement, Ship
from .ilp import solve_ship

# Role -> {module_id: value}. Values are relative weights; tune as real stats land.
# Until module stats are captured, these encode "what a role cares about" so the
# packer prefers the right modules. Replace with stat-derived values later.
# Role -> {module_id: value}. Generators (Capacitor, Power Generator) are NOT
# listed here — they carry no role value and are auto-fit to the minimum the
# powergrid constraint requires (see values_for_role).
ROLE_PROFILES: dict[str, dict[str, float]] = {
    "combat": {
        "weapon-receiver": 10.0,
        "hull-repairer": 2.0,
        "propulsion-engine": 1.0,
    },
    "mining": {
        "material-processor": 10.0,
        "cargo-container": 6.0,
        "mini-printer": 4.0,
        "propulsion-engine": 1.0,
    },
    "tank": {
        "hull-repairer": 10.0,
        "command-pod": 2.0,
        "propulsion-engine": 1.0,
    },
    "speed": {
        "propulsion-engine": 10.0,
        "leap": 6.0,
        "fuel-bay": 4.0,
    },
    "explore": {
        "passive-gravity-scanner": 10.0,
        "fuel-bay": 6.0,
        "cargo-container": 3.0,
        "propulsion-engine": 2.0,
        "command-pod": 1.0,
    },
    # Hauler: cargo is the priority; fuel bays are a small reserve. Cargo is
    # valued higher per-cell so it fills first; a capped number of fuel bays
    # slots in around it.
    "cargo": {
        "cargo-container": 10.0,  # 6 cells -> 1.67 / cell (priority)
        "fuel-bay": 4.0,          # 10 cells -> 0.4 / cell (secondary reserve)
    },
}

# Optional per-role default module caps, surfaced to the UI so selecting a role
# loads a sensible loadout. Blank/absent here = unlimited (bounded by space/power).
ROLE_DEFAULT_CAPS: dict[str, dict[str, int]] = {
    "cargo": {"fuel-bay": 2},  # small fuel reserve; cargo-container intentionally uncapped
}

# Guaranteed minimums per role — each fit must include at least one of these,
# drawn from the "essential utility" set: leap, propulsion-engine, command-pod,
# passive-gravity-scanner, fuel-bay, cargo-container, power-generator.
ROLE_MINIMUMS: dict[str, dict[str, int]] = {
    "combat":  {"propulsion-engine": 1},
    "mining":  {"propulsion-engine": 1, "cargo-container": 1, "weapon-receiver": 1},
    "tank":    {"propulsion-engine": 1, "command-pod": 1},
    "speed":   {"propulsion-engine": 1, "leap": 1, "fuel-bay": 1},
    "explore": {"propulsion-engine": 1, "passive-gravity-scanner": 1},
    "cargo":   {"cargo-container": 1, "fuel-bay": 1},
}

# Hard per-ship caps enforced on EVERY fit regardless of role or UI input.
# (Power generators aren't capped here — they're already auto-fit to the minimum
# the powergrid constraint needs, via the value-0 rule in values_for_role.)
GLOBAL_CAPS: dict[str, int] = {
    "hull-repairer": 2,
    "passive-gravity-scanner": 1,
    "command-pod": 1,
    "weapon-receiver": 1,
    "propulsion-engine": 1,
    "repeater": 1,
}

# Modules guaranteed on EVERY fit regardless of role.
GLOBAL_MINIMUMS: dict[str, int] = {
    "passive-gravity-scanner": 1,
    "weapon-receiver": 1,
    "command-pod": 1,
    "propulsion-engine": 1,
    "repeater": 1,
}

# Modules a given role must never place (value forced to 0).
ROLE_EXCLUDE: dict[str, set[str]] = {
    "combat": {"mini-printer", "material-processor"},
}


@dataclass
class FitResult:
    fit: Fit
    value: float
    powergrid_used: float       # consumption
    powergrid_total: float      # generated (base + fitted generators)
    cells_used: int
    cells_total: int

    def summary(self, modules: dict[str, Module]) -> str:
        counts = self.fit.module_counts()
        lines = [
            f"Role value: {self.value:.1f}",
            f"Powergrid:  {self.powergrid_used:.1f} consumed / "
            f"{self.powergrid_total:.1f} MW generated",
            f"Space:      {self.cells_used} / {self.cells_total} cells "
            f"({self.cells_used / max(self.cells_total,1):.0%})",
            "Modules:",
        ]
        for mid, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            lines.append(f"  {n:>2}x {modules[mid].name}")
        return "\n".join(lines)


# When "fill remaining" is on, leftover space is packed with these utility
# modules only (per-cell value, cargo > fuel > capacitor so cargo is preferred
# and capacitors slot into the small gaps). Values are tiny so role modules and
# their caps always take precedence.
FILL_PER_CELL: dict[str, float] = {
    "cargo-container": 0.005,
    "fuel-bay": 0.004,
    "capacitor": 0.003,
}


def values_for_role(
    role: str, modules: dict[str, Module], fill_remaining: bool = False
) -> dict[str, float]:
    profile = ROLE_PROFILES.get(role, {})
    excluded = ROLE_EXCLUDE.get(role, set())
    values = {}
    for mid, m in modules.items():
        if not m.occupies_grid or m.is_child:
            continue
        if mid in excluded:
            values[mid] = 0.0                                # role forbids this module
            continue
        is_gen = m.powergrid_output_mw > 0
        is_fill = fill_remaining and mid in FILL_PER_CELL
        is_global_min = mid in GLOBAL_MINIMUMS
        if mid in profile and not is_gen:
            values[mid] = profile[mid]                       # role priority
        elif is_fill:
            values[mid] = FILL_PER_CELL[mid] * max(1, m.size)  # designated filler
        elif is_gen:
            values[mid] = 0.0                                # generator: fit minimum
        elif is_global_min:
            values[mid] = 0.5                                # always worth placing once
        elif fill_remaining:
            values[mid] = 0.0                                # exclude non-fillers
        else:
            values[mid] = 0.01                              # default arbitrary fill
    return values


def optimize(
    ship: Ship,
    modules: dict[str, Module],
    role: str,
    max_per_module: dict[str, int] | None = None,
    fill_remaining: bool = False,
) -> FitResult:
    values = values_for_role(role, modules, fill_remaining)

    # Enforce hard global caps (e.g. ≤2 hull repairers, ≤1 scanner/command pod)
    # on top of any role/UI caps, so they hold on every fit.
    caps = dict(max_per_module or {})
    for mid, gcap in GLOBAL_CAPS.items():
        caps[mid] = min(caps.get(mid, gcap), gcap)

    # Merge role minimums with global minimums (take the higher of the two).
    minimums = dict(ROLE_MINIMUMS.get(role, {}))
    for mid, gmin in GLOBAL_MINIMUMS.items():
        minimums[mid] = max(minimums.get(mid, 0), gmin)

    # Single global ILP: handles overlap, per-module caps, and powergrid exactly.
    total_value, placements = solve_ship(ship, modules, values, caps,
                                         min_per_module=minimums or None)
    fit = Fit(ship_id=ship.id, placements=placements)

    cells_used = sum(len(p.cells) for p in fit.placements)
    return FitResult(
        fit=fit,
        value=total_value,
        powergrid_used=fit.powergrid_used(modules),
        powergrid_total=fit.powergrid_generated(modules, ship.base_powergrid_mw),
        cells_used=cells_used,
        cells_total=ship.total_cells,
    )
