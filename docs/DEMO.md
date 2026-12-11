# Demo Script (3–5 Minutes)

Follows Section 18 of [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) against the seeded **December 2026 (`2026-12`)** dataset (with **November 2026 (`2026-11`)** seeded as a read-only published historical archive).

## 0:00 — Problem & Data Model
- Open **Dashboard** (`/`) and explain the separation between **brand/process demand** (calendar profiles + coverage rules) and **employee daily schedule** (WORK / off entries).

## 0:30 — Setup & Live Rule Change
- Open **Setup** (`/setup`) → **Brands** and **Calendars**: show `Glowbar` (`ALWAYS_365`) vs `Urbanloop` (`MON_SAT_EXCEPT_HOLIDAYS`).
- Open **Assignments**: show `Aarav` (`PRIMARY` on Glowbar CS/ACC/NDR) and `Isha` (`FLOATER` `BACKUP`).
- Open **Coverage Rules**: show `ApexGear CS` Monday minimum `2` (or add a live coverage rule).

## 1:15 — Generate the Monthly Roster
- Go to **Schedule** (`/roster`), confirm **2026-12** (`Current Month` — or click `▶` to customize future months like `2027-01`, or `◀` to view the read-only `2026-11` archive).
- You already have a seeded December draft, or click **Generate New Draft** → **Build Schedule** to generate a fresh version via OR-Tools CP-SAT.
- Switch to **Dashboard** (`/`) to show solver stats and BLOCKER / WARNING / INFO counts.

## 1:45 — Walk Through the Five Views
- On **Roster**, switch across **Company** (grouped by pod), **Pod** (pod lead pinned on top), **Brand** (pick `Glowbar` — sole 365 resource, or `ApexGear` — shared min-2), **Process**, and **Employee**.
- Point out weekend/holiday shading (`Holi`, `Spring Festival`, `Ram Navami`), status colours, and the **Coverage Strip** below the grid.

## 2:30 — Conflict Detection & Manual Edit
- Open **Issues** (`/issues`) and expand `Kinetix` (`UNAVOIDABLE_GAP`: sole employee `Zoya` on approved leave, no skilled backup).
- Return to **Roster**, click a `WORK` cell, flip to `WEEKLY_OFF`, click **Save & Lock** → see the instant delta-validation toast (`Closed ... opened ...`) and the `🔒` lock + red corner marker.

## 3:15 — Leave Flow, What-If Impact, Suggestions & Repair
- Open **Leaves** (`/leaves`), find `Aarav`'s `PENDING` leave (`2026-12-14` to `2026-12-16`), click **Preview Impact** to see `Glowbar` CS/ACC/NDR gaps before saving, then click **Approve Leave**.
- Go to **Issues** → click **Re-check Stale Plan**, expand a `Glowbar` gap, click **Show Ranked Suggestions**, and **Apply** `Use backup Isha` (or click **Repair Locally** to review the bounded-region diff in `DiffViewer` before applying).

## 4:15 — Publish Gate & Revised Draft
- Hover over disabled **Publish Roster** to view remaining blockers.
- Click **Accept with Reason** on remaining unavoidable gaps, then click **Publish Roster**.
- On **Roster**, click **Create Revised Draft** to show how published rosters stay official while a new draft is edited, and click **Export CSV**.
- Open **Audit** (`/audit`) to show the complete chronological change trail.
