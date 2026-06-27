"""Zero-dependency web server for the EVE Frontier fitting tool.

Uses only the Python stdlib (http.server) so it runs without pip installs.

    python server.py            # serves http://localhost:8000

Routes:
    GET  /                 -> web/index.html
    GET  /web/<file>       -> static assets
    GET  /api/ship         -> ship list (parts + stats)
    GET  /api/modules      -> module catalog
    POST /api/optimize     -> {ship_id, role, caps} -> optimized fit
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from engine import load_modules, load_ships, optimize
from engine.optimizer import ROLE_PROFILES, ROLE_DEFAULT_CAPS

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"

MODULES = load_modules()
SHIPS = load_ships()

CONTENT_TYPES = {
    ".html": "text/html", ".js": "application/javascript",
    ".css": "text/css", ".json": "application/json",
}


def ship_to_dict(ship):
    return {
        "id": ship.id, "name": ship.name,
        "powergrid_total_mw": ship.powergrid_total_mw,
        "structure": ship.structure, "propulsion": ship.propulsion,
        "fuel_energy": ship.fuel_energy,
        "total_cells": ship.total_cells,
        "parts": [
            {"id": p.id, "name": p.name, "grid": p.grid,
             "accepts_categories": list(p.accepts_categories)}
            for p in ship.parts
        ],
    }


def module_to_dict(m):
    return {
        "id": m.id, "name": m.name, "category": m.category,
        "shape": [list(c) for c in m.shape],
        "powergrid_usage_mw": m.powergrid_usage_mw,
        "powergrid_output_mw": m.powergrid_output_mw,
        "is_parent": m.is_parent, "is_child": m.is_child,
        "occupies_grid": m.occupies_grid,
        "size": m.size, "stats": m.stats,
    }


def _trim_grid(grid):
    """Remove fully-empty ('.') border rows and columns; return at least [['#']]?"""
    rows = [list(r) for r in grid]
    # drop empty rows
    rows = [r for r in rows if any(ch == "#" for ch in r)]
    if not rows:
        return ["."]
    w = max(len(r) for r in rows)
    rows = [r + ["."] * (w - len(r)) for r in rows]
    # find non-empty column range
    cols_used = [c for c in range(w) if any(rows[r][c] == "#" for r in range(len(rows)))]
    c0, c1 = min(cols_used), max(cols_used)
    return ["".join(r[c0:c1 + 1]) for r in rows]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self._serve_file(WEB / "index.html")
        if path == "/api/ship":
            return self._send(200, [ship_to_dict(s) for s in SHIPS.values()])
        if path == "/api/modules":
            return self._send(200, {
                "modules": [module_to_dict(m) for m in MODULES.values()],
                "roles": list(ROLE_PROFILES.keys()),
                "role_default_caps": ROLE_DEFAULT_CAPS,
            })
        if path.startswith("/web/"):
            return self._serve_file(WEB / path[len("/web/"):])
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/api/module/shape":
            return self._save_shape(req)
        if self.path == "/api/part/grid":
            return self._save_grid(req)
        if self.path != "/api/optimize":
            return self._send(404, {"error": "not found"})
        ship = SHIPS.get(req.get("ship_id")) or next(iter(SHIPS.values()))
        role = req.get("role", "combat")
        fill = bool(req.get("fill_remaining"))
        # Role default caps (e.g. cargo reserves some fuel); UI caps take precedence.
        caps = {**ROLE_DEFAULT_CAPS.get(role, {}), **(req.get("caps") or {})}
        if fill:
            # The fill option's whole point is to pack leftover space with these,
            # so they must not be capped while it's on.
            for k in ("cargo-container", "fuel-bay", "capacitor"):
                caps.pop(k, None)
        result = optimize(ship, MODULES, role, max_per_module=caps or None,
                          fill_remaining=fill)
        return self._send(200, {
            "role": role,
            "value": round(result.value, 2),
            "powergrid_used": round(result.powergrid_used, 2),
            "powergrid_total": result.powergrid_total,
            "cells_used": result.cells_used,
            "cells_total": result.cells_total,
            "module_counts": result.fit.module_counts(),
            "placements": [
                {"module_id": p.module_id, "part_id": p.part_id,
                 "cells": [list(c) for c in p.cells]}
                for p in result.fit.placements
            ],
        })

    def _save_shape(self, req):
        """Persist a module's shape to data/modules.json and reload."""
        global MODULES
        mid = req.get("module_id")
        shape = req.get("shape")  # list of [r, c]
        if not mid or shape is None:
            return self._send(400, {"error": "module_id and shape required"})
        path = ROOT / "data" / "modules.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        found = False
        for m in doc["modules"]:
            if m["id"] == mid:
                m["shape"] = [list(c) for c in shape]
                m["shape_confidence"] = "user"
                found = True
                break
        if not found:
            return self._send(404, {"error": f"no module {mid}"})
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        MODULES = load_modules()
        return self._send(200, {"ok": True, "module_id": mid,
                                "size": len(shape)})

    def _save_grid(self, req):
        """Persist a ship part's grid to data/ships.json and reload."""
        global SHIPS
        sid = req.get("ship_id")
        pid = req.get("part_id")
        grid = req.get("grid")  # list of strings of '#'/'.'
        if not pid or grid is None:
            return self._send(400, {"error": "part_id and grid required"})
        # trim fully-empty border rows/cols
        grid = _trim_grid(grid)
        path = ROOT / "data" / "ships.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        ships = doc["ships"]
        ship = next((s for s in ships if s["id"] == sid), ships[0])
        part = next((p for p in ship["parts"] if p["id"] == pid), None)
        if part is None:
            return self._send(404, {"error": f"no part {pid}"})
        part["grid"] = grid
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        SHIPS = load_ships()
        cells = sum(row.count("#") for row in grid)
        return self._send(200, {"ok": True, "part_id": pid, "cells": cells,
                                "w": len(grid[0]) if grid else 0, "h": len(grid)})

    def _serve_file(self, fp: Path):
        if not fp.exists() or not fp.is_file():
            return self._send(404, {"error": f"no {fp.name}"})
        ctype = CONTENT_TYPES.get(fp.suffix, "application/octet-stream")
        self._send(200, fp.read_bytes(), ctype)


def main(port=None):
    import os
    port = port or int(os.environ.get("PORT", 8000))
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"EVE Frontier Fitter -> http://localhost:{port}")
    print(f"  {len(SHIPS)} ship(s), {len(MODULES)} modules loaded")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
