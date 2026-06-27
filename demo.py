"""Demo: run the optimizer for every role against the placeholder ship.

    python demo.py
"""
from engine import load_modules, load_ships, optimize
from engine.optimizer import ROLE_PROFILES


def render_part(part, placements_by_cell):
    """ASCII render of a part grid with module initials placed in cells."""
    out = []
    for r, row in enumerate(part.grid):
        line = []
        for c, ch in enumerate(row):
            if ch != "#":
                line.append(" ")
            elif (r, c) in placements_by_cell:
                line.append(placements_by_cell[(r, c)])
            else:
                line.append(".")
        out.append("".join(line))
    return out


def main():
    ships = load_ships()
    modules = load_modules()
    ship = ships["creation-39-tm81"]

    print(f"Ship: {ship.name}")
    print(f"Total fittable cells: {ship.total_cells}, Powergrid: {ship.powergrid_total_mw} MW")
    print(f"Powergrid ceiling = {int(ship.powergrid_total_mw / 0.1)} modules\n")

    for role in ROLE_PROFILES:
        result = optimize(ship, modules, role)
        print("=" * 56)
        print(f"ROLE: {role.upper()}")
        print(result.summary(modules))

        # Visual per-part layout using first letter of each module.
        initials = {mid: modules[mid].name[0] for mid in modules}
        by_part: dict[str, dict] = {}
        for p in result.fit.placements:
            cellmap = by_part.setdefault(p.part_id, {})
            for cell in p.cells:
                cellmap[cell] = initials[p.module_id]
        print("Layout:")
        for part in ship.parts:
            rows = render_part(part, by_part.get(part.id, {}))
            print(f"  [{part.name}]")
            for row in rows:
                print(f"    {row}")
        print()


if __name__ == "__main__":
    main()
