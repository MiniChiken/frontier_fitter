// EVE Frontier fitting optimizer — frontend

const CELL = 22, GAP = 1;
// Spatial layout of parts in a 3x3 conceptual grid (col, row), matching the game.
const LAYOUT = {
  "left-top": [0, 0], "nose": [1, 0], "right-top": [2, 0],
  "left-wing": [0, 1], "core": [1, 1], "right-wing": [2, 1],
  "left-flap": [0, 2], "center-bottom": [1, 2], "right-flap": [2, 2],
};

// Distinct colors per module id (assigned on load).
const PALETTE = [
  "#ff5a1f", "#3b82f6", "#22c55e", "#eab308", "#a855f7",
  "#ec4899", "#14b8a6", "#f97316", "#64748b", "#06b6d4",
  "#84cc16", "#f43f5e", "#8b5cf6",
];

let SHIP = null, MODULES = {}, ROLES = [], COLORS = {};
let activeRole = "combat";
const canvas = document.getElementById("grid");
const ctx = canvas.getContext("2d");

async function init() {
  SHIP = (await (await fetch("/api/ship")).json())[0];
  const md = await (await fetch("/api/modules")).json();
  ROLES = md.roles;
  md.modules.forEach((m, i) => {
    MODULES[m.id] = m;
    if (m.occupies_grid && !m.is_child) COLORS[m.id] = PALETTE[Object.keys(COLORS).length % PALETTE.length];
  });

  document.getElementById("shipName").textContent = SHIP.name;
  renderRoles();
  renderCaps();
  layoutCanvas();
  drawShip(null);
  document.getElementById("optimizeBtn").addEventListener("click", runOptimize);
  document.getElementById("fillRemaining").addEventListener("change", runOptimize);
  setupViewNav();
  setupCanvasHover();
  renderModuleEditor();
  renderGridEditor();
  runOptimize();
}

// ---- Hover tooltip: map cursor -> part/cell -> module ----
let tooltipEl = null;
function setupCanvasHover() {
  tooltipEl = document.createElement("div");
  tooltipEl.className = "gridTooltip";
  tooltipEl.style.display = "none";
  document.body.appendChild(tooltipEl);

  canvas.addEventListener("mousemove", e => {
    const rect = canvas.getBoundingClientRect();
    // account for CSS scaling of the canvas
    const x = (e.clientX - rect.left) * (canvas.width / rect.width);
    const y = (e.clientY - rect.top) * (canvas.height / rect.height);
    const hit = cellAt(x, y);
    const mid = hit && FILLED[`${hit.partId}:${hit.r},${hit.c}`];
    if (mid) {
      const m = MODULES[mid];
      tooltipEl.innerHTML = `<div class="tt-head"><span class="tt-sw" style="background:${COLORS[mid]}"></span>${m.name}</div>
        <div class="tt-cat">${m.category}</div>
        <div class="tt-stats">${buildStatsHTML(m)}</div>`;
      tooltipEl.style.display = "block";
      tooltipEl.style.left = (e.clientX + 14) + "px";
      tooltipEl.style.top = (e.clientY + 14) + "px";
      canvas.style.cursor = "pointer";
    } else {
      tooltipEl.style.display = "none";
      canvas.style.cursor = "default";
    }
  });
  canvas.addEventListener("mouseleave", () => {
    tooltipEl.style.display = "none";
    canvas.style.cursor = "default";
  });
}

// Reverse-map canvas pixel -> {partId, r, c} for a fittable cell, else null.
function cellAt(x, y) {
  for (const part of SHIP.parts) {
    const pos = PARTPOS[part.id];
    if (!pos) continue;
    const c = Math.floor((x - pos.x) / (CELL + GAP));
    const r = Math.floor((y - pos.y) / (CELL + GAP));
    if (r < 0 || c < 0 || r >= part.grid.length || c >= part.grid[0].length) continue;
    if (part.grid[r][c] === "#") return { partId: part.id, r, c };
  }
  return null;
}

// Friendly labels + units for every known stat key.
const STAT_LABELS = {
  volume_m3: ["Volume", "m³"],
  mass_kg: ["Mass", "kg"],
  powergrid_output_mw: ["Powergrid Output", "MW"],
  capacitor_gj: ["Capacitor", "GJ"],
  cap_recharge_gj_s: ["Capacitor Recharge", "GJ/s"],
  activation_cost_gj: ["Activation Cost", "GJ"],
  duration_s: ["Activation Time", "s"],
  warp_fuel_multiplier: ["Warp Fuel Multiplier", "×"],
  cargo_bonus_m3: ["Cargo Capacity Bonus", "m³"],
  fuel_capacity_m3: ["Fuel Capacity Bonus", "m³"],
  hp_repaired: ["Structure HP Repaired", "HP"],
  hull_rep_per_s: ["Repair Rate", "HP/s"],
};
const SKIP_STATS = new Set(["inventory_m3", "fuel_tank_units"]); // legacy placeholders

function fmtNum(v) {
  if (typeof v !== "number") return String(v);
  // thousands separators for whole numbers >= 1000
  return Number.isInteger(v) && Math.abs(v) >= 1000
    ? v.toLocaleString("en-US") : String(v);
}
function humanize(k) {
  return k.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
}

function buildStatsHTML(m) {
  const rows = [];
  rows.push(["Footprint", `${m.shape.length} cells`]);
  rows.push(["Powergrid Use", `${m.powergrid_usage_mw} MW`]);
  if (m.powergrid_output_mw) rows.push(["Powergrid Output", `+${m.powergrid_output_mw} MW`]);
  if (m.is_parent) rows.push(["Type", "Parent (unlocks children)"]);

  const s = m.stats || {};
  for (const [k, v] of Object.entries(s)) {
    if (v === 0 || v == null || SKIP_STATS.has(k) || k === "powergrid_output_mw") continue;
    const meta = STAT_LABELS[k];
    const label = meta ? meta[0] : humanize(k);
    const unit = meta ? meta[1] : "";
    rows.push([label, `${fmtNum(v)}${unit ? " " + unit : ""}`]);
  }
  return rows.map(([k, v]) =>
    `<div class="tt-row"><span class="tt-k">${k}</span><span class="tt-v">${v}</span></div>`
  ).join("");
}

function setupViewNav() {
  document.querySelectorAll(".navBtn").forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll(".navBtn").forEach(b => b.classList.toggle("active", b === btn));
      const view = btn.dataset.view;
      document.getElementById("fitView").style.display = view === "fit" ? "grid" : "none";
      document.getElementById("modulesView").style.display = view === "modules" ? "block" : "none";
      document.getElementById("gridsView").style.display = view === "grids" ? "block" : "none";
      if (view === "fit") { layoutCanvas(); runOptimize(); }
    };
  });
}

const EDIT_W = 7, EDIT_H = 7; // paint canvas size per module
function renderModuleEditor() {
  const wrap = document.getElementById("moduleCards");
  wrap.innerHTML = "";
  Object.values(MODULES).filter(m => m.occupies_grid && !m.is_child).forEach(m => {
    const card = document.createElement("div");
    card.className = "modCard";
    const filled = new Set(m.shape.map(([r, c]) => `${r},${c}`));
    card.innerHTML = `
      <div class="head">
        <span class="sw" style="background:${COLORS[m.id] || '#888'}"></span>
        <div><div class="nm">${m.name}</div><div class="cat">${m.category}</div></div>
        <span class="size" data-size>${m.shape.length} cells</span>
      </div>
      <div class="paint" style="grid-template-columns:repeat(${EDIT_W},20px)"></div>
      <div class="tools"><button data-clear>Clear</button></div>
      <div class="saved" data-saved></div>`;
    const paint = card.querySelector(".paint");
    for (let r = 0; r < EDIT_H; r++) {
      for (let c = 0; c < EDIT_W; c++) {
        const cell = document.createElement("div");
        cell.className = "pcell" + (filled.has(`${r},${c}`) ? " on" : "");
        cell.dataset.r = r; cell.dataset.c = c;
        cell.onclick = () => { cell.classList.toggle("on"); saveShape(m.id, card); };
        paint.appendChild(cell);
      }
    }
    card.querySelector("[data-clear]").onclick = () => {
      paint.querySelectorAll(".pcell.on").forEach(c => c.classList.remove("on"));
      saveShape(m.id, card);
    };
    wrap.appendChild(card);
  });
}

function normalizeShape(cells) {
  if (!cells.length) return [];
  const minR = Math.min(...cells.map(c => c[0]));
  const minC = Math.min(...cells.map(c => c[1]));
  return cells.map(([r, c]) => [r - minR, c - minC]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
}

// ---- Ship grid editor ----
const MARGIN = 2;
function renderGridEditor() {
  const wrap = document.getElementById("partCards");
  wrap.className = "moduleCards parts";
  wrap.innerHTML = "";
  SHIP.parts.forEach(part => buildPartCard(wrap, part));
}

function buildPartCard(wrap, part) {
  const h = part.grid.length, w = part.grid[0].length;
  const EH = h + MARGIN * 2, EW = w + MARGIN * 2;
  const card = document.createElement("div");
  card.className = "modCard partCard";
  card.innerHTML = `
    <div class="head">
      <div><div class="nm">${part.name}</div><div class="cat">${part.id}</div></div>
      <span class="size" data-size>${countCells(part.grid)} cells · ${w}×${h}</span>
    </div>
    <div class="paint" style="grid-template-columns:repeat(${EW},15px)"></div>
    <div class="tools"><button data-clear>Clear</button></div>
    <div class="saved" data-saved></div>`;
  const paint = card.querySelector(".paint");
  for (let r = 0; r < EH; r++) {
    for (let c = 0; c < EW; c++) {
      const pr = r - MARGIN, pc = c - MARGIN;
      const inPart = pr >= 0 && pr < h && pc >= 0 && pc < w && part.grid[pr][pc] === "#";
      const cell = document.createElement("div");
      cell.className = "pcell" + (inPart ? " on" : " margin");
      cell.onclick = () => {
        cell.classList.toggle("on");
        cell.classList.toggle("margin", !cell.classList.contains("on"));
        saveGrid(part, card, EW, EH);
      };
      paint.appendChild(cell);
    }
  }
  card.querySelector("[data-clear]").onclick = () => {
    paint.querySelectorAll(".pcell").forEach(c => {
      c.classList.remove("on"); c.classList.add("margin");
    });
    saveGrid(part, card, EW, EH);
  };
  wrap.appendChild(card);
}

function countCells(grid) { return grid.reduce((s, r) => s + (r.split("#").length - 1), 0); }

function trimGridJS(grid) {
  let rows = grid.filter(r => r.includes("#"));
  if (!rows.length) return ["."];
  const w = Math.max(...rows.map(r => r.length));
  rows = rows.map(r => r.padEnd(w, "."));
  const cols = [];
  for (let c = 0; c < w; c++) if (rows.some(r => r[c] === "#")) cols.push(c);
  const c0 = cols[0], c1 = cols[cols.length - 1];
  return rows.map(r => r.slice(c0, c1 + 1));
}

let gridTimer = {};
function saveGrid(part, card, EW, EH) {
  const cells = [...card.querySelectorAll(".pcell")];
  const grid = [];
  for (let r = 0; r < EH; r++) {
    let row = "";
    for (let c = 0; c < EW; c++) row += cells[r * EW + c].classList.contains("on") ? "#" : ".";
    grid.push(row);
  }
  const trimmed = trimGridJS(grid);
  part.grid = trimmed; // local state for optimizer + re-render
  card.querySelector("[data-size]").textContent =
    `${countCells(trimmed)} cells · ${trimmed[0].length}×${trimmed.length}`;
  clearTimeout(gridTimer[part.id]);
  gridTimer[part.id] = setTimeout(async () => {
    const res = await (await fetch("/api/part/grid", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ship_id: SHIP.id, part_id: part.id, grid: trimmed }),
    })).json();
    if (res.ok) {
      const s = card.querySelector("[data-saved]");
      s.textContent = "✓ saved"; setTimeout(() => s.textContent = "", 1500);
    }
  }, 350);
}

let saveTimer = {};
function saveShape(mid, card) {
  const cells = [...card.querySelectorAll(".pcell.on")]
    .map(c => [parseInt(c.dataset.r), parseInt(c.dataset.c)]);
  const shape = normalizeShape(cells);
  card.querySelector("[data-size]").textContent = `${shape.length} cells`;
  clearTimeout(saveTimer[mid]);
  saveTimer[mid] = setTimeout(async () => {
    const res = await (await fetch("/api/module/shape", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ module_id: mid, shape }),
    })).json();
    if (res.ok) {
      MODULES[mid].shape = shape.map(c => [...c]);
      const s = card.querySelector("[data-saved]");
      s.textContent = "✓ saved"; setTimeout(() => s.textContent = "", 1500);
    }
  }, 300);
}

function renderRoles() {
  const el = document.getElementById("roles");
  el.innerHTML = "";
  ROLES.forEach(r => {
    const d = document.createElement("div");
    d.className = "role" + (r === activeRole ? " active" : "");
    d.textContent = r;
    d.onclick = () => { activeRole = r; renderRoles(); renderCaps(); runOptimize(); };
    el.appendChild(d);
  });
}

// General cap presets, plus per-role overrides ("" = unlimited).
const GENERAL_CAPS = { "weapon-receiver": 1, "repeater": 1, "capacitor": 8, "power-generator": 1,
  "hull-repairer": 2, "propulsion-engine": 1, "fuel-bay": 2, "cargo-container": 6,
  "command-pod": 1, "passive-gravity-scanner": 1, "material-processor": 4,
  "mini-printer": 2, "leap": 1 };
const ROLE_CAP_OVERRIDES = {
  cargo: { "cargo-container": "", "fuel-bay": 2 },           // max cargo, small fuel reserve
  combat: { "mini-printer": 0, "material-processor": 0 },    // no crafting modules on combat
};
function capsForRole(role) {
  return { ...GENERAL_CAPS, ...(ROLE_CAP_OVERRIDES[role] || {}) };
}

function renderCaps() {
  const el = document.getElementById("caps");
  el.innerHTML = "";
  const caps = capsForRole(activeRole);
  Object.values(MODULES).filter(m => m.occupies_grid && !m.is_child).forEach(m => {
    const row = document.createElement("div");
    row.className = "capRow";
    row.innerHTML = `<label>${m.name}<span class="cat">${m.category}</span></label>
      <input type="number" min="0" data-id="${m.id}" value="${caps[m.id] ?? ""}" placeholder="∞">`;
    el.appendChild(row);
  });
}

function collectCaps() {
  const caps = {};
  document.querySelectorAll("#caps input").forEach(i => {
    if (i.value !== "") caps[i.dataset.id] = parseInt(i.value, 10);
  });
  return caps;
}

// Compute pixel size and per-part origins so the 3x3 layout packs neatly.
let PARTPOS = {};
function layoutCanvas() {
  // measure each part, group widths per column and heights per row
  const colW = [0, 0, 0], rowH = [0, 0, 0];
  SHIP.parts.forEach(p => {
    const [c, r] = LAYOUT[p.id];
    const w = p.grid[0].length, h = p.grid.length;
    colW[c] = Math.max(colW[c], w);
    rowH[r] = Math.max(rowH[r], h);
  });
  const PADC = 1; // cell padding between part columns/rows
  const cx = [0]; for (let i = 0; i < 3; i++) cx[i + 1] = cx[i] + (colW[i] + PADC) * (CELL + GAP);
  const cy = [0]; for (let i = 0; i < 3; i++) cy[i + 1] = cy[i] + (rowH[i] + PADC) * (CELL + GAP);
  PARTPOS = {};
  SHIP.parts.forEach(p => {
    const [c, r] = LAYOUT[p.id];
    const w = p.grid[0].length;
    // center each part within its column slot
    const slotW = colW[c] * (CELL + GAP);
    const ox = cx[c] + (slotW - w * (CELL + GAP)) / 2 + 20;
    PARTPOS[p.id] = { x: ox, y: cy[r] + 20 };
  });
  canvas.width = cx[3] + 40;
  canvas.height = cy[3] + 40;
}

let FILLED = {}; // "part:r,c" -> module_id, for hover lookup
function drawShip(fit) {
  ctx.fillStyle = "#0d0808";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Map of "part:r,c" -> module_id from fit
  const filled = {};
  if (fit) fit.placements.forEach(p =>
    p.cells.forEach(([r, c]) => { filled[`${p.part_id}:${r},${c}`] = p.module_id; }));
  FILLED = filled;

  SHIP.parts.forEach(part => {
    const pos = PARTPOS[part.id];
    ctx.fillStyle = "#9b8a82";
    ctx.font = "10px Segoe UI";
    ctx.fillText(part.name.toUpperCase(), pos.x, pos.y - 6);

    part.grid.forEach((row, r) => {
      for (let c = 0; c < row.length; c++) {
        if (row[c] !== "#") continue;
        const x = pos.x + c * (CELL + GAP);
        const y = pos.y + r * (CELL + GAP);
        const mod = filled[`${part.id}:${r},${c}`];
        if (mod) {
          ctx.fillStyle = COLORS[mod] || "#888";
          ctx.fillRect(x, y, CELL, CELL);
        } else {
          ctx.fillStyle = "#1d1413";
          ctx.fillRect(x, y, CELL, CELL);
          ctx.strokeStyle = "#2a1c19";
          ctx.strokeRect(x + .5, y + .5, CELL - 1, CELL - 1);
        }
      }
    });
  });

  // Draw perimeter outline around each placement so same-color stacked modules
  // are visually distinct — interior edges (shared between cells of the same
  // module) are skipped; only the boundary edges get the bright stroke.
  if (fit) {
    ctx.lineWidth = 1.5;
    fit.placements.forEach(p => {
      const pos = PARTPOS[p.part_id];
      const cellSet = new Set(p.cells.map(([r, c]) => `${r},${c}`));
      const base = COLORS[p.module_id] || "#888";
      // Bright outline: blend module color toward white for contrast
      ctx.strokeStyle = blendToWhite(base, 0.55);
      ctx.beginPath();
      p.cells.forEach(([r, c]) => {
        const x = pos.x + c * (CELL + GAP);
        const y = pos.y + r * (CELL + GAP);
        if (!cellSet.has(`${r - 1},${c}`)) { ctx.moveTo(x, y);        ctx.lineTo(x + CELL, y); }
        if (!cellSet.has(`${r + 1},${c}`)) { ctx.moveTo(x, y + CELL); ctx.lineTo(x + CELL, y + CELL); }
        if (!cellSet.has(`${r},${c - 1}`)) { ctx.moveTo(x, y);        ctx.lineTo(x, y + CELL); }
        if (!cellSet.has(`${r},${c + 1}`)) { ctx.moveTo(x + CELL, y); ctx.lineTo(x + CELL, y + CELL); }
      });
      ctx.stroke();
    });
    ctx.lineWidth = 1;
  }
}

// Blend a hex color toward white by `t` (0=original, 1=white).
function blendToWhite(hex, t) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const mix = v => Math.round(v + (255 - v) * t).toString(16).padStart(2, "0");
  return `#${mix(r)}${mix(g)}${mix(b)}`;
}

async function runOptimize() {
  const btn = document.getElementById("optimizeBtn");
  const status = document.getElementById("status");
  btn.disabled = true; status.textContent = "Solving…";
  const t = performance.now();
  try {
    const res = await (await fetch("/api/optimize", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ship_id: SHIP.id, role: activeRole, caps: collectCaps(),
        fill_remaining: document.getElementById("fillRemaining").checked }),
    })).json();
    drawShip(res);
    updateMeters(res);
    updateLegend(res);
    renderShipStats(res.module_counts);
    status.textContent = `Solved in ${Math.round(performance.now() - t)} ms · ${res.placements.length} modules placed`;
  } catch (e) {
    status.textContent = "Error: " + e.message;
  } finally {
    btn.disabled = false;
  }
}

function updateMeters(res) {
  const pgPct = res.powergrid_total > 0 ? (res.powergrid_used / res.powergrid_total) * 100 : 0;
  const spPct = (res.cells_used / res.cells_total) * 100;
  document.getElementById("pgFill").style.width = pgPct + "%";
  document.getElementById("spFill").style.width = spPct + "%";
  document.getElementById("pgText").textContent =
    `${res.powergrid_used} consumed · ${res.powergrid_total} generated MW`;
  document.getElementById("spText").textContent =
    `${res.cells_used} / ${res.cells_total} cells (${Math.round(spPct)}%)`;
}

function computeShipStats(moduleCounts) {
  const s = { cargo_m3: 0, fuel_m3: 0, hull_rep_hp_s: 0,
               capacitor_gj: 0, cap_recharge_gj_s: 0,
               leap_count: 0, prop_count: 0, weapon_count: 0,
               scanner_count: 0, command_pod: 0 };
  for (const [mid, count] of Object.entries(moduleCounts)) {
    const m = MODULES[mid]; if (!m) continue;
    const ms = m.stats || {};
    if (ms.cargo_bonus_m3)    s.cargo_m3          += ms.cargo_bonus_m3    * count;
    if (ms.fuel_capacity_m3)  s.fuel_m3            += ms.fuel_capacity_m3  * count;
    if (ms.hull_rep_per_s)    s.hull_rep_hp_s      += ms.hull_rep_per_s    * count;
    if (ms.capacitor_gj)      s.capacitor_gj       += ms.capacitor_gj      * count;
    if (ms.cap_recharge_gj_s) s.cap_recharge_gj_s  += ms.cap_recharge_gj_s * count;
    if (mid === "leap")                    s.leap_count    += count;
    if (mid === "propulsion-engine")       s.prop_count    += count;
    if (mid === "weapon-receiver")         s.weapon_count  += count;
    if (mid === "passive-gravity-scanner") s.scanner_count += count;
    if (mid === "command-pod")             s.command_pod   += count;
  }
  return s;
}

function renderShipStats(counts) {
  const el = document.getElementById("shipStats");
  const s = computeShipStats(counts);
  const rows = [];

  // Storage
  if (s.cargo_m3 || s.fuel_m3) {
    rows.push(['<div class="statSection">STORAGE</div>', ""]);
    if (s.cargo_m3)  rows.push(["Cargo",     `${s.cargo_m3.toLocaleString()} m³`]);
    if (s.fuel_m3)   rows.push(["Fuel Bay",  `${s.fuel_m3.toLocaleString()} m³`]);
  }

  // Engineering
  if (s.hull_rep_hp_s || s.capacitor_gj) {
    rows.push(['<div class="statSection">ENGINEERING</div>', ""]);
    if (s.hull_rep_hp_s)    rows.push(["Hull Repair",    `${s.hull_rep_hp_s.toFixed(1)} HP/s`]);
    if (s.capacitor_gj)     rows.push(["Capacitor",      `${s.capacitor_gj} GJ`]);
    if (s.cap_recharge_gj_s) rows.push(["Cap Recharge", `${s.cap_recharge_gj_s.toFixed(1)} GJ/s`]);
  }

  // Propulsion
  if (s.prop_count || s.leap_count) {
    rows.push(['<div class="statSection">PROPULSION</div>', ""]);
    if (s.prop_count) {
      const warpPct = Math.round(Math.pow(1 - 0.55, s.prop_count) * 100);
      const propM = MODULES["propulsion-engine"];
      const thrusters = s.prop_count * ((propM?.unlocks_children?.[0]?.count) || 0);
      rows.push(["Prop Engines",    `${s.prop_count}`]);
      rows.push(["Warp Fuel",       `${warpPct}% of base`]);
      if (thrusters) rows.push(["Ext. Thrusters", `${thrusters}`]);
    }
    if (s.leap_count) rows.push(["Leap Drives", `${s.leap_count} × 40 GJ / 10s`]);
  }

  // Weapons
  if (s.weapon_count) {
    rows.push(['<div class="statSection">WEAPONS</div>', ""]);
    rows.push(["Cutting Lasers", `${s.weapon_count}`]);
  }

  // Systems (capability modules — no numeric stats, presence matters)
  if (s.scanner_count || s.command_pod) {
    rows.push(['<div class="statSection">SYSTEMS</div>', ""]);
    if (s.command_pod)   rows.push(["Command Pod",      "fitted"]);
    if (s.scanner_count) rows.push(["Gravity Scanner",  "abilities enabled"]);
  }

  if (!rows.length) { el.innerHTML = '<div class="empty">No stats available.</div>'; return; }
  el.innerHTML = rows.map(([k, v]) =>
    v === "" ? k : `<div class="statRow"><span class="statK">${k}</span><span class="statV">${v}</span></div>`
  ).join("");
}

function updateLegend(res) {
  const el = document.getElementById("legend");
  el.innerHTML = "";
  const counts = res.module_counts;
  const ids = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
  if (!ids.length) { el.innerHTML = '<div class="empty">No modules placed.</div>'; return; }
  ids.forEach(id => {
    const m = MODULES[id];
    const row = document.createElement("div");
    row.className = "legRow";
    row.innerHTML = `<span class="swatch" style="background:${COLORS[id]}"></span>
      <span>${m.name}<span class="cat"> · ${m.category}</span></span>
      <span class="count">${counts[id]}</span>`;
    el.appendChild(row);
  });
}

init();
