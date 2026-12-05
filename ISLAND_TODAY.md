# Island Today

This optional dashboard uses the existing offline catalog, calendar, hemisphere and device-clock implementation. The six sections are Happening today (island events), Available to catch (uncollected critters whose schedule matches), Upcoming events (next seven calendar days), Limited-time shopping, Seasonal crafting and Leaving this month (uncollected creatures at the end of their seasonal window). Active island, shopping and seasonal events appear in separate sections; upcoming events are not duplicated in active sections. Event and recipe links navigate to existing tracker pages; catch links search the appropriate collection with the missing filter. Events use inclusive calendar dates; event host hours, weather, unlocks and Switch time travel are not directly observed.

Each section starts collapsed except Happening today. Empty or disabled sections are hidden. Each expanded section initially shows three entries; See more reveals the rest. Customize your dashboard stores order, enabled sections and disclosure state in browser localStorage scoped to the installation and user ID. These preferences are device/browser specific and are not part of database backups. The account-level opening-page preference is stored in an add-only `users.landing_page` migration; existing users retain Overview. Overview remains independently accessible at `/overview`. Collections opens Fish.

The server renders a usable fallback and provides an authenticated, non-cacheable `/api/today` snapshot. The snapshot includes only uncollected critters (not the full catalog) and calendar windows for the previous, current and next year. The browser projects the live date and minute using the existing clock, without polling every second or minute. It refreshes saved collection state when revisiting/focusing the page, reconnecting, completing offline sync, or changing dates. If an update fails, the last loaded data remains visible with a status note. Without JavaScript, reload for fresh data; disclosure widgets and links still work.

Existing calendar coverage limits remain unchanged, including lunar-date verification and lack of individual shopping merchandise checkmarks. The dashboard intentionally adds no progress charts, additional external dependencies or collection tables. No catalog or artwork changes are included.

## Validation

- `python -m unittest discover -s tests -v`
- `node tests/test_today.js`, `node tests/test_clock.js`, `node tests/test_offline.js`
- `python scripts/test_today_browser.py` (optional development test using Jinja2 and Playwright/Chromium; simulated cookie/storage jar and rendered actual template; not an authenticated Flask deployment)
- GitHub Actions now exercises the dashboard route and its snapshot in the authenticated container smoke test.

Local Flask-dependent tests cannot run in the isolated build environment; run CI before redeployment.
