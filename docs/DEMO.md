# How to Demo Smart Roster in 4 Minutes

Follows Section 18 of [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) against the seeded **December 2026 (`2026-12`)** dataset (with **November 2026 (`2026-11`)** seeded as a read-only published historical archive).

## 0:00 — Home Checklist & Build Draft
- Open **Home** (`/`) and point out the plain-language 3-step checklist (`Check the inputs`, `Build the schedule`, `Fix problems and publish`), status banner (`Draft ready. 7 problems stop you from publishing.`), and `What needs your attention`.
- Optionally open **Schedule** (`/roster`) → **Build new draft** → **Build draft** to generate a fresh December 2026 draft live in a few seconds.

## 0:45 — Show the Problem Groups
- Click **Problems** (`/issues`) and walk through **Setup problems (1)** (`Crestline ACC has nobody assigned`) and **Schedule problems (6)** (`Kinetix`, `Skyline`, `Crestline NDR`, `PureLeaf CS`).
- Point out that every group tells a clear story with plain dates (`Tue 1 Dec`), a recommended **Apply this fix** button, **See other options**, and **Show on schedule**.

## 1:30 — Open Aarav's Leave, See the Impact, Approve and Cover
- Open **Leaves** (`/leaves`) and find **Aarav's** waiting request (`Mon 14 Dec` – `Wed 16 Dec` on `Glowbar`).
- Click **See what happens if I approve** — show the plain-English impact summary (`Glowbar CS`, `ACC`, `NDR` uncovered; suggested cover **Isha**).
- Click **Approve and cover with Isha** to approve the leave, re-check the draft, and assign Isha automatically.

## 2:15 — Fix a Problem & Edit a Cell Manually
- Return to **Problems** and fix `Crestline ACC` via **Assign someone to Crestline ACC** in **Team & Rules**, and apply one-click recommended fixes on schedule gaps.
- Open **Schedule** (`/roster`): hover any cell for a full-sentence tooltip, click a red dot to inspect/fix via the slide-over side panel, and click a `W` box to change it to **Weekly off** -> **Save & Lock** (showing the 🔒 lock icon and instant problem update).

## 3:15 — Client Coverage, Leave as is & Publish
- Open **Client Coverage** (`/coverage`) to show the colour-first client grid (`Show only clients with problems` on by default, `Missing 1` only on gap cells).
- Back on **Problems**, click **Leave as is** on any remaining unavoidable gap, enter a written reason, and click **Publish**.
- Open **History** (`/audit`) to show every change logged in plain English sentences.
