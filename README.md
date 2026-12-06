# ACNH Tracker

An independent, English-language Animal Crossing: New Horizons collection tracker designed for a Raspberry Pi 4 (8 GB) or another Docker host.

- **Runtime:** Python 3.12, Flask, Gunicorn, SQLite, HTML/CSS and JavaScript
- **One Docker container:** no Node.js runtime, external database, or Home Assistant required
- **Data:** six collection categories and offline bundled artwork. Includes all 924 documented DIY and cooking recipes with artwork. For the catalog audit and migration, see [DIY catalog update](DIY_CATALOG_UPDATE.md).
- **Per-user:** accounts, checkmarks, hemisphere, timezone, checklist preferences, and theme
- **Tracker:** seasonal/current-time availability, a hidden left-edge filter drawer with live filters, typo-tolerant search, compact cards, larger Art cards, DIY progressive browsing and event/checklist pages
- **Recovery:** personal progress export/import, timestamped complete backup, database backup, admin-only verified restore, and persistent `/data` storage

## Deploy to a Raspberry Pi with Portainer

Source: `https://github.com/LuxtineSDG470/acnh-tracker`  
Image: `ghcr.io/luxtinesdg470/acnh-tracker:latest`

1. Commit the project to the repository's `main` branch, **including** `.github/workflows/docker-publish.yml`, `bundle/catalog.json` and `bundle/artwork-pack.zip`.
2. Wait for the GitHub Actions build, tests and multi-architecture (ARM64/AMD64) image publication to succeed. Set the GHCR package to public, or configure Portainer with registry credentials.
3. In Portainer, deploy from the repository using `compose.portainer.yaml`. Its external `shared-net` network must already exist; use `compose.yaml` for a host without that network.
4. By default open `http://YOUR-PI-IP:5050` (adjust `ACNH_PORT` to change it). Register the first administrator account and sign in. All built-in collections load automatically.
5. To update, push to GitHub, wait for a successful image build, and **re-pull/redeploy** in Portainer. A container restart by itself does not pull a new image.

The application's data directory is mounted separately as `/opt/acnh-tracker-data:/data`. **Never remove or replace it while updating the code.** The container prepares the bind mount at startup, then runs as UID 10001. A new install does not need manual `chown` on a normal local Docker filesystem.

The supplied `compose.portainer.yaml` requires the existing external `shared-net` Docker network. If you do not use that network, deploy with `compose.yaml` instead. For a local build, use `docker compose -f compose.local-build.yaml up -d --build`.

## Developer checks

```bash
python -m unittest discover -s tests -v
python scripts/verify_bundle.py
node --check app/static/app.js
node tests/browser_logic.js
```

The `tests/` folder is **development/CI code**. It is needed in GitHub but is not copied into the deployed Docker image. GitHub Actions runs those tests before publishing. `scripts/verify_bundle.py` checks all packaged artwork paths against catalog items. There is no dependency on the old tracker source or migration modules.

### Test organization

The six `test_*.py` modules group Python tests by catalog, collections,
dashboard, clock/daily tasks, data management and infrastructure. Common
fixtures live in `tests/support.py`. Run a single Python group, for example:

```bash
python -m unittest discover -s tests -p test_dashboard.py -v
```

The four JavaScript regression groups run through `node tests/browser_logic.js`.
The four optional real-browser fixtures run with Playwright and Chromium:

```bash
CHROMIUM_PATH=/usr/bin/chromium python tests/browser.py
# Or select individual fixtures: clock, collection_preferences, filter_drawer, today
CHROMIUM_PATH=/usr/bin/chromium python tests/browser.py clock filter_drawer
```

When upgrading from a release with individual or version-numbered test files,
replace the entire repository `tests/` folder instead of merging it. Remove
these retired development scripts from `scripts/` as well:
`test_clock_browser.py`, `test_collection_preferences_browser.py`,
`test_filter_drawer_browser.py`, and `test_today_browser.py`.
Do not remove your application data directory or the other maintenance scripts.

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

Open **Island Today** for the combined Overview and island journal. Each creature collection shows up to three uncollected in-season recommendations below its progress: seasonal before year-round, then available now, later today, hours ended today, then fewest consecutive months remaining, then rarity. Off-hours seasonal entries can outrank currently available year-round creatures; all show catch hours. Calendar sections remain collapsible with three-entry previews. Use **Preferences → Customize your dashboard** to enable recommendations, hide/reorder calendar sections, or reset the account layout. Choose Island Today / Overview or Collections as the opening page. Both old dashboard URLs still work. See [ISLAND_TODAY.md](ISLAND_TODAY.md).
