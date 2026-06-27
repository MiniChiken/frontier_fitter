# Data Capture Guide

We're building the knowledge base from screenshots because no public Cycle 6 dataset exists yet. Here's exactly what to grab. Drop screenshots in `captures/` and I'll transcribe them into `data/`.

## Priority 1 — Ship part grids (the Tetris boards)

For **one ship to start** (the Creation #39-TM81 is fine), I need a clean shot of the **fitting/grid screen** (your image 1) where I can count cells.

- A high-res screenshot where individual grid cells are countable.
- If possible, an **empty** version (no modules placed) so I can trace each part's true shape.
- Tell me the **name of each part** if the game labels them (nose, wing, core, flap, etc.).

➡️ This is the single most valuable capture. The optimizer can't pack shapes until I know each board's exact cell layout.

## Priority 2 — Module tooltips (stats)

For each module, hover/click to get its detail card and screenshot it. I need:

- **Name** + category
- **Powergrid usage** (MW)
- **CPU usage** if it exists (didn't appear in your shots — does Cycle 6 use CPU?)
- The module's **shape** — how many cells and what arrangement it occupies
- Role stats: damage/DPS, mining yield, repair amount, velocity bonus, EHP/resist, scan range, etc.
- Whether it's a **parent** (unlocks child slots) and how many children, OR a **child**

Batch these — even 5–10 modules lets me prove out the optimizer.

## Priority 3 — Ship summary panels

Your images 2 (structure/propulsion/fuel) and 3 (powergrid list) are exactly right. One set per ship hull.

## Open questions for you (answer when you know)

1. Is there a **CPU** budget too, or only Powergrid in Cycle 6?
2. Can modules be **rotated** when placing them on the grid?
3. Do parts **restrict categories** (e.g. wings only take weapons), or can anything go anywhere there's space?
4. Do **child modules** ever cost powergrid, or always free? (You said free — just confirming it holds across modules.)
5. Are part grids **fixed per hull**, or do they change as you swap structural modules?

Don't worry about getting everything at once — Priority 1 (one full grid screenshot) plus a handful of module tooltips is enough for me to build and demo the optimizer end-to-end.
