# Maintenance cleanup

Based on the Dashboard & Filter Update. No catalog, artwork, database schema,
collection progress, or visitor schedules were changed.

- Removed the unused standalone dashboard catch projection; category-level ranked
  recommendations remain the sole catch preview implementation.
- Removed collapse settings from the current layout format. Existing stored JSON,
  old browser preferences, pending writes, and restored backups can contain the
  retired `open` key; the current code accepts it and discards it while retaining
  order, hidden sections, and the existing account revision. New saves use the
  two-field layout. No database reset or bulk rewrite is needed.
- Removed obsolete Overview/customization selectors and the retired single-facet
  JavaScript widget. Renamed `bunny.html` to `event_recipes.html`; the old public
  Bunny Day route remains available. If copying files over an existing checkout,
  delete `app/templates/bunny.html` as well.
- Centralized browser clock/time-zone/cookie helpers. The filter pre-render
  script, clock, and daily checklist share these helpers. Server fallbacks remain.
- Calculate seasonal urgency and rarity rank on the server once for all months;
  both initial rendering and the browser use those values. The browser still
  determines active catch hours locally for immediate updates. Overview totals
  are also calculated once on the server and reused for live display.
- Kept migrations, correction manifests, legacy routes, older rarity-name
  compatibility, offline synchronization, and the optional DIY import workflow.
  The artwork archive is unchanged, including identical images with distinct paths.

## Validation

- 128 Python tests discovered: 94 passed, 34 skipped (Flask unavailable locally).
- All four JavaScript test files passed, all browser scripts syntax-checked.
- 288 full-catalog original/updated ranking snapshots exactly matched; the new
  test also compares server and browser recommendations across both hemispheres.
- Four Chromium fixtures passed (clock, collection filters, dashboard, drawer).
- Workflow shell and embedded Python syntax validated; catalog archive validated.
- All six bundle files byte-identical to the previous release (1,240 items,
  1,240 mappings, 1,276 image files).
- Net application source size: 242,792 to 241,069 bytes, approximately 0.7% smaller
  before this notes file. This conservative pass does not achieve the proposed
  15–25% target; deeper rendering/CSS consolidation requires additional testing.
- Flask-authenticated routes and live Docker deployment still require GitHub CI.
