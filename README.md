# ACNH Tracker

An independent, English-language Animal Crossing: New Horizons collection tracker designed for a Raspberry Pi 4 (8 GB) or another Docker host.

- **Runtime:** Python 3.12, Flask, Gunicorn, SQLite, HTML/CSS and JavaScript
- **One Docker container:** no Node.js runtime, external database, or Home Assistant required
- **Data:** 21 collection categories, 7,180 base collectibles and 35,102 indexed spreadsheet artwork assets, alongside the original offline artwork bundle. Includes all 924 documented DIY and cooking recipes with artwork. For the catalog audit and migration, see [DIY catalog update](DIY_CATALOG_UPDATE.md).
- **Per-user:** accounts, checkmarks, hemisphere, timezone, checklist preferences, and theme
- **Tracker:** seasonal/current-time availability, a hidden left-edge filter drawer with live filters, typo-tolerant search, compact cards, larger Art cards, DIY progressive browsing and event/checklist pages
- **Collection history:** Recently collected, Oldest collected and Recently changed sorting in every category, a Recent changes shortcut, local-time collection timestamps, and a 12-second Undo notification. Older checkmarks receive one shared upgrade timestamp labeled Previously collected. Offline changes retain their interaction time; personal progress exports and complete backups preserve history.
- **Island journal:** temporary collection milestones, global collectible search, event rewards, golden-tool progress and weekly turnip forecasts. See [Journal features](#island-journal-features) for details.
- **Recovery:** personal progress export/import, timestamped complete backup, database backup, admin-only verified restore, and persistent `/data` storage

## Deploy to a Raspberry Pi with Portainer

Source: `https://github.com/LuxtineSDG470/acnh-tracker`  
Image: `ghcr.io/luxtinesdg470/acnh-tracker:latest`

1. Commit the project to the repository's `main` branch, **including** `.github/workflows/docker-publish.yml`, `bundle/catalog.json` and the manifest in `bundle/artwork-groups/`. Publish its matching ZIPs as GitHub Release Assets before updating the manifest.
2. Wait for the GitHub Actions build, validation and multi-architecture (ARM64/AMD64) image publication to succeed. Set the GHCR package to public, or configure Portainer with registry credentials.
3. In Portainer, deploy from the repository using `compose.portainer.yaml`. Its external `shared-net` network must already exist; use `compose.yaml` for a host without that network.
4. By default open `http://YOUR-PI-IP:5050` (adjust `ACNH_PORT` to change it). Register the first administrator account and sign in. All built-in collections load automatically.
5. To update, push to GitHub, wait for a successful image build, and **re-pull/redeploy** in Portainer. A container restart by itself does not pull a new image.

The application's data directory is mounted separately as `/opt/acnh-tracker-data:/data`. **Never remove or replace it while updating the code.** The container prepares the bind mount at startup, then runs as UID 10001. A new install does not need manual `chown` on a normal local Docker filesystem.

The supplied `compose.portainer.yaml` requires the existing external `shared-net` Docker network. If you do not use that network, deploy with `compose.yaml` instead. For a local build, use `docker compose -f compose.local-build.yaml up -d --build`.

## Repository artwork library

The [collection ZIPs](bundle/artwork-groups/README.md) are the installable artwork source. The [item index](spreadsheet-artwork/index/README.md) links each collectible to its archive. The versioned manifest records the complete SHA-256 of each ZIP and image, permanent asset IDs, human-readable member names and original installation aliases. Fossil filenames include the full catalog species name and the piece.

## Collection and artwork navigation

Collections are grouped into Museum, Island, Achievements, Memorabilia, Home and Wardrobe. Account visibility remains independent, including automatic hiding of completed collections. Settings and global search still provide access to hidden collections. Artwork preferences are per account, and the existing persistent spreadsheet artwork cache is reused without downloading it again. See [spreadsheet update](SPREADSHEET_UPDATE.md) and [identity update](CATALOG_IDENTITY_UPDATE.md).

### Automatic artwork recovery

Docker contains the artwork manifest rather than the archive bytes. The unprivileged worker checks GitHub main at startup and every six hours, derives the versioned GitHub release from its pinned manifest, verifies the published manifest and archive/image SHA-256 checksums, and reuses valid named or hash-based cached images. The first installation can start without artwork while downloading, or use manually preloaded archives. After synchronization the persistent artwork remains available offline. A failed pass retries after 30 seconds with backoff up to one hour. Set `ACNH_AUTO_ARTWORK=0` for a single offline pass. Deploy the matching application image to install new catalog records.

The worker stages missing and changed images in `/data/.artwork-library/objects` and publishes their lookup table by atomic replacement. While a release is being prepared, the tracker continues serving the previous release. Existing custom artwork, collection keys, and account history are preserved. Keep the persistent volume when redeploying. Data & backups reports the last completed integrity scan.

## Development workflow

For this personal project, routine updates are committed directly to `main` without opening pull requests. Review the changes and run available regression checks before committing. Use descriptive commit messages and preserve existing catalog identities and persistent data. GitHub Actions validates and publishes the Docker image after each applicable push; only redeploy after the build and publication succeed. If validation fails, correct the issue or revert the offending commit rather than deploying an unverified image. Do not rewrite published history to remove routine development records.

### Optional variation tracking

Enable **Track individual colors and patterns** under Preferences, then open a collectible's detail page. Labeled variations are tracked separately for furniture, clothing, gyroids, fencing, tools and goods, and character photo frames. Image styles and genuine/counterfeit images never become variation checkmarks. Base completion, milestones, historical dates and existing names are unchanged; existing base ownership does not imply any particular variant. The setting is off by default and disabling it preserves the saved variation history.

Personal progress JSON version 2.2 includes variation ownership and last-change timestamps (including unchecks); older exports without that field leave variation progress unchanged even in replace mode. Full SQLite backups include the new table and account setting. Variation IDs now retain the original label as an immutable compatibility anchor, backed by the versioned source-row identity registry. A confirmed workbook label rename keeps the same ID, checkmark and timestamp. See [variation identity reconciliation](VARIATION_IDENTITY.md). Variations with indistinguishable labels or no distinct workbook labels cannot be tracked independently. Variation controls reuse the account- and installation-scoped offline checkmark queue. Open a collectible detail page while connected; pending check/uncheck interactions update immediately, survive browser restarts in local storage, and replay on reconnection with their original timestamps. Newer server changes win; a queued retired choice retains its historical identity. Uncached pages still need the tracker connection. Browser storage must be enabled; clearing offline data discards pending changes.

### Collection-wide variation progress and artwork integrity

With variation tracking enabled, applicable collection pages show full-category totals and per-item counts. Missing/completed variation filters are separate from base ownership; the summary links use all base items so already-owned objects remain accessible. Preferences show each category's variant total. No old history is rekeyed or reset.

For an on-demand checksum verification and repair on the Docker host:

```sh
docker exec --user 10001:10001 ACNH-Tracker python -m app.artwork_sync --offline
```

This command verifies cached artwork and repairs missing or changed files from the active verified release. Changed GitHub ZIPs are cached on the volume for offline repair. The worker and manual command share one synchronization lock.

## Release validation

```bash
python -m unittest -v validation
python scripts/verify_bundle.py
node --check app/static/app.js
node validation/browser_logic.js
```

The `validation/` package contains quality checks, not experimental features.
GitHub Actions runs these checks before publication; the production Docker image
contains only runtime application files and bundled assets. `scripts/verify_bundle.py`
checks packaged artwork paths against catalog items. The optional
`bash scripts/verify_installation.sh` checks an already-running installation.

### Validation organization

Python groups cover catalog, collections, dashboard, clock/daily tasks, data management, infrastructure, spreadsheets, variations and archive synchronization. Shared fixtures live in `validation/support.py`.
The package registers these groups for standard-library unittest discovery.
Run a single group with, for example:

```bash
python -m unittest -v validation.dashboard
```

The four JavaScript groups run through `node validation/browser_logic.js`.
The five optional browser fixtures use Playwright and Chromium:

```bash
CHROMIUM_PATH=/usr/bin/chromium python -m validation.browser
# Or select individual groups: clock, collection_preferences, filter_drawer, today
CHROMIUM_PATH=/usr/bin/chromium python -m validation.browser clock filter_drawer
```

When updating an older repository, remove the retired `tests/` directory and
`scripts/pi-smoke-test.sh` after installing their replacements. If present from
an earlier release, remove the four retired standalone browser verification
scripts as well (`test_clock_browser.py`, `test_collection_preferences_browser.py`,
`test_filter_drawer_browser.py`, `test_today_browser.py`). Do not remove the data
volume or any other maintenance scripts. If branch protection requires the old
GitHub job names, update required status checks to the new validation job names.

## Data and safety

- Your checkmarks, accounts, backups and locally saved artwork live in the Docker volume, not the GitHub repository.
- Exported full-backup ZIPs and SQLite backups contain private account data and password hashes. Keep them private.
- A full backup restore replaces current user data. Preview/validate it first and test recovery on a separate installation.
- Import/export of current **collection progress** remains supported. The retired previous-application source ZIP importer, standalone artwork uploader, and previous-app SQLite migrator are not part of this release.
- The bundled catalog/artwork are release assets. Only publicly distribute imagery and data for which you have appropriate rights.
- The application is an unofficial fan project and is not affiliated with Nintendo.

## Releases

See [REPAIR_NOTES.md](REPAIR_NOTES.md) for the reliability changes and verification status. This repair does **not** change the database schema.

See [EVENT_CALENDAR.md](EVENT_CALENDAR.md) for the expanded island calendar, seasonal crafting pages, and shopping events.

### Island Today

Open **Island Today** for the combined Overview and island journal. Each creature collection shows up to three uncollected in-season recommendations below its progress: seasonal before year-round, then available now, later today, hours ended today, then fewest consecutive months remaining, then rarity. Off-hours seasonal entries can outrank currently available year-round creatures; all show catch hours. Calendar sections are expanded with compact three-entry previews; possible visitors and daily activities remain collapsible. Use **Preferences → Customize your dashboard** to enable recommendations, hide/reorder calendar sections, or reset the account layout. Choose Island Today / Overview or Collections as the opening page. Both old dashboard URLs still work. See [ISLAND_TODAY.md](ISLAND_TODAY.md).

## Extended collections and visibility

- Gyroids: 36 unique types, not color variants; Music: 107 obtainable K.K. songs; Nook Miles: 99 permanent achievements, each with one checkmark for full completion. No tier tracking, manual counters or Nook Miles+ task list.
- In Profile, each collection can be set to Automatic (visible until fully collected), Always show, or Always hide. Hidden collections remain accessible by search and Profile. Automatic visibility recalculates from exact counts, including after an uncheck or a catalog expansion. Museum totals remain limited to fish, insects, sea creatures, fossils and art.
- New records seed without overwriting existing checkmarks and custom images. The current catalog includes 7,180 base collectibles across 21 collections; the original artwork bundle is supplemented by the persistent spreadsheet artwork cache. Full Nook Miles postcard coverage remains a separate task. The optional **Prepare gyroid and music artwork** workflow retrieves missing exact-name artwork into a separate artifact, not the live database. The supplied artwork bundle has been integrated; no workflow is needed to install it. Brewstoid uses the supplied game icon, converted losslessly to PNG.
- References: [Gyroids](https://nookipedia.com/wiki/Gyroid/New_Horizons), [K.K. songs](https://nookipedia.com/wiki/K.K._Slider_song_list), [Nook Miles](https://nookipedia.com/wiki/Nook_Miles), [community data](https://github.com/Norviah/animal-crossing). The larger audit of older event rewards and remaining catalog details is not complete.

## Island journal features

- Search via the navigation search icon, independently of collection filters. Exact collectible pages reuse the collection card and checkmark. Search displays at most 100 results; refine the query for more.
- Collection milestones at 25%, 50%, 75% and 100% are recorded per account; only newly crossed thresholds produce a transient notification. Seasonal recipe milestones share the same mechanism. Previously achieved thresholds are recorded silently when the relevant group is next changed.
- Event pages include the 92 Nook Shopping seasonal item names and a selection of celebration rewards, with item references, account-owned checkmarks, and dates. Color variants and all event prizes are not exhaustively included. Existing DIY entries reuse their recipe checkmarks; the legacy Spooky wall, flooring and rug checkmarks are copied to the reward group once. No new reward image binaries were obtained; existing matching artwork is reused, otherwise an item-reference link is shown.
- Golden tools: open DIY Recipes. Fish and insect totals use the existing catalog checkmarks; other unlock counters are manually entered. A completed unlock count does not automatically mark its recipe learned.
- Turnip advisor: open the link under Island Today visitors or Daily checklist. Enter your own island’s Sunday price (not necessarily what you paid) and known Monday–Saturday AM/PM quotes. The local forecasting engine uses the [reverse-engineered ACNH rules](https://mcpower.github.io/turnips/info/) to estimate pattern probabilities and future price ranges, using the immediately preceding week when recorded or a manual previous-pattern choice. Missing prices and first-ever purchase are supported. Forecasts are approximate, not guaranteed. The week changes Sunday at 5 AM using the tracker clock. Historical weeks remain accessible for correction; existing purchase quantities are retained but no longer displayed. No external service or extra dependencies.
- New tables are additive and initialized automatically. Full SQLite/ZIP backups include milestones, golden progress and turnip journals; personal collection exports include rewards and dates, but not the golden counters, turnip journal or milestones.

Game references: [seasonal shopping list](https://nookipedia.com/wiki/Nook_Shopping_seasonal_event), [event calendar](https://nookipedia.com/wiki/Event/New_Horizons), [Fishing Tourney](https://nookipedia.com/wiki/Fishing_Tourney), [Bug-Off](https://nookipedia.com/wiki/Bug-Off), [Wedding Season](https://nookipedia.com/wiki/Wedding_Season), [Toy Day](https://nookipedia.com/wiki/Toy_Day), [Turkey Day](https://nookipedia.com/wiki/Turkey_Day), [golden tools](https://nookipedia.com/wiki/Golden_Tool), and [turnip rules](https://nookipedia.com/wiki/Item:Turnips_(New_Horizons)).

### Gardening

Track 89 living plant varieties in Collections → Gardening. Plant acquisition, hybrid notes, growth and hemisphere-specific shrub bloom dates are included. The museum summary remains separate. All 89 plant varieties have bundled inventory artwork. No separate artwork workflow is required for installation. The optional **Prepare gardening artwork** workflow remains a maintenance utility. Existing checkmarks and custom artwork are preserved.

### Nook Miles artwork

See [Nook Miles postcard reconciliation](NOOK_MILES_POSTCARDS.md) for the current per-achievement audit. The 15 bundled game icons are retained but suppressed in the collection, detail and search views. 84 of 99 full postcards have been published; 15 newer cards remain missing. The corrected preparation workflow targets the full listing card for 84 exact workbook-matched achievements; it produces review artifacts before release. Completion uses one binary checkmark, without a tier list.

The **Prepare Nook Miles card artwork** workflow captures the complete rendered listing cards from [AC Miles](https://acmiles.com/) with dates hidden, using the [creator's permitted website asset reuse with attribution](https://github.com/MariuszDabrowski/ac-miles). It validates exact source names, workbook IDs and stamp counts and produces `acnh-nook-miles-artwork-bundle` with the proposed catalog, artwork pack, audit and preview. The [Nook Miles Carrd guide](https://nookmiles.carrd.co/) covers newer achievements, but screenshot reuse permission and completion must be reviewed separately. No generic fallback icons are retrieved by default. Review the output before publishing the versioned artwork release; the live catalog and account history are not modified by preparation.

## Spreadsheet catalog expansion

See [Spreadsheet update and artwork download instructions](SPREADSHEET_UPDATE.md) for the current 21-collection catalog, account artwork preferences, genuine/counterfeit comparison, and local artwork cache. These supersede earlier counts and Nook Miles artwork status elsewhere in this historical README.

### Catalog identity and fossil names
See [CATALOG_IDENTITY_UPDATE.md](CATALOG_IDENTITY_UPDATE.md) for the upgrade and compatibility details.

### Catalog reconciliation

The catalog reconciliation policy is **0.2** and combines the version with a content digest of the retained catalog, spreadsheet overlay and correction files. A changed source or policy automatically reapplies metadata on startup without renaming storage keys or altering progress. The Data & backups page shows the packaged revision. Run `python scripts/audit_catalog.py --output catalog-audit.json` for field coverage, source discrepancies and artwork assignment gaps across all collections. This audit checks retained evidence, not independent completeness against the live game. It reports workbook field coverage and validates the complete workbook details schema when the regenerated overlay is published.


### ACNH 3.x source audit

See [ACNH 3.x completeness audit](ACNH_3_AUDIT.md). The release audit verifies the 840 retained source rows and 156 collectible keys against the original workbook's fingerprinted source-ID digests. Use `python scripts/audit_catalog.py --workbook "Editors' Copy - Data Spreadsheet for ACNH.xlsx" --output catalog-audit.json` for the optional full sheet comparison, including untracked rows.

### Remaining workbook collections

See [the remaining collection audit](REMAINING_COLLECTIONS.md) for the final current-scope source inventory, separate-scope decisions, and reproducible workbook comparison. All 26,598 retained source ID/name pairs and 35,102 source image URLs are checked against independent workbook reference digests; 2,008 other source rows are accounted for separately. This audit does not change collectibles or account progress.

### Artwork identity review

See [Artwork identity audit](ARTWORK_IDENTITY_AUDIT.md) for the read-only duplicate and variation identity report and optional review pages. File integrity does not prove visual identity.

### Encoded catalog storage

New and existing Docker installations now default to authoritative binary
catalog metadata. User accounts, checkmarks, permanent IDs and history retain
their existing formats. Startup verifies a catalog checkpoint and reuses it
when unchanged; source corrections and spreadsheet/Paradise enrichment update
existing binary records directly. Newly introduced rows are encoded during
final catalog publication. Complete backup ZIPs reconstruct conventional JSON metadata for
portable recovery. Raw SQLite backups from encoded installations require an
encoded-aware tracker version. To return to compatibility storage, set
`ACNH_ENCODED_STORAGE=0` and restart **with the current image** before using an
older image. Keep a current complete backup before upgrading or downgrading;
the initial safety snapshot captures the state before the first encoded-mode
catalog installation or upgrade, and is not a substitute for later progress
backups. On a brand-new installation this snapshot may have an empty catalog.
