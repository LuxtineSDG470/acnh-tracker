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

## Second maintenance pass

- Removed inactive numbered pagination (the live DIY Show more/Show all flow is unchanged), unused page-size constant and unused template context.
- Reuse parsed catch schedules instead of parsing every critter's calendar twice in the collection route; share half-open interval checks within Python and within JavaScript.
- All dashboard lists share one DOM update routine; signatures use visible fields instead of serializing entire schedules, and include names, icons and recipe links.
- Collection groups and event recipe grids share Jinja macros, preserving category-specific markup and the art gallery. Tests render the shared markup instead of counting duplicate source strings.
- Removed the retired event-card styles and overwritten sidebar-grid layout; consolidated redundant CSS declarations.
- Kept migrations, old bookmarks, server fallback, browser-local clock updates, offline recovery, and account layout synchronization. No schema or catalog change.
- Application source: 241,069 to 239,452 bytes (0.67% reduction for this pass).
- 128 tests discovered: 94 passed, 34 skipped (Flask unavailable); all four Node test files and all four Chromium fixtures passed. The dashboard fixture now verifies unchanged DOM rows across a minute transition. Workflow scripts and artwork bundle validated.
- All bundle files byte-identical to the preceding release. Live Flask and Docker remain unverified locally. The CSS cascade and Python/JavaScript render paths still offer further cleanup opportunities.

## Third maintenance pass

- One shared dashboard section definition drives the Python server, browser and
  pinned section label. Both dashboard and profile embed the same state fragment.
  The account layout format, fixed section placement and legacy migration remain.
- Calculate all six collection totals in one grouped SQLite query, preserving
  empty categories, user isolation, separate DIY totals and orphan exclusions.
  Avoid an additional decorated route call at the main landing page.
- Remove overridden collection card CSS, including obsolete metadata flex styles.
  Measured card geometry and key computed styles matched the previous stylesheet
  for six categories in ten viewport/theme combinations in Chromium.
- Application source: 239,452 to 239,177 bytes (including the new shared JSON
  definition and template). Cumulative reduction from the original cleanup
  baseline: 1.49%. Conservative consolidation, not a
  15–25% size reduction. No production files need manual deletion for this pass.
- 130 Python tests discovered: 96 passed, 34 skipped (Flask unavailable locally).
  All four Node test files and all four Chromium fixtures passed; workflow
  syntax and the artwork archive validated. All bundle files byte-identical.
- Browser/server schedule projections and row rendering remain deliberately
  separate for immediate server rendering and offline live time updates.
  Database migrations, compatibility routes and recovery paths are unchanged.
  Live Flask and Docker deployment still require GitHub CI.

## Fourth maintenance release (multiple passes)

- Database access: collections and event recipe pages now share a single indexed
  catalog/ownership/artwork query instead of three separate reads per category.
  Counts exclude orphan checkmarks; account and category boundaries are preserved.
- Server simplification: reuse the critter category constant and checklist week
  parser; express the existing add-only user schema migrations as one loop.
- Browser: share the checkmark display routine for online and offline changes;
  batch visible-card cache writes by category, keeping the pending queue and
  existing cached names. A 924-card fixture confirms one snapshot write instead
  of 924. Reuse the browser clock's date-part formatter by time zone.
- Styling: remove superseded mobile grid and hidden desktop-navigation rules;
  consolidate the base item-grid declarations. All six card category layouts
  matched the previous release in 10 viewport/theme combinations.
- Validation: 131 Python tests discovered, 97 passed, 34 skipped (Flask is not
  installed and could not be downloaded here); four Node suites and four
  Chromium fixtures passed. Python/JavaScript syntax and workflow smoke scripts
  checked. Bundle verifier passed (1,240 items, 1,240 mappings, 1,276 images).
- All bundle files byte-identical to Pass 3. No schema additions, data resets,
  removed production files or changes to the account/collection format.
- Source bytes: 239,177 to 238,242 this release (-0.39%); cumulative reduction
  from 242,792 bytes is 1.87%. Larger reduction requires a deeper architectural
  redesign; keep live server/browser paths and data safety checks until their
  replacements have equivalent coverage. Live Flask/Docker remain unverified.
