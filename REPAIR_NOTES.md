# Reliability repair — December 5, 2026

This is a general repair of the supplied source archive (commit 7f212df23f61e3cbe44647413f82df8d1cd43254). No specific failing screen or log was supplied, so the actual reported problem is not yet identified.

## Changes

- Invalid progress JSON roots now return an error instead of an HTTP 500; existing progress is not erased by these invalid uploads.
- Collection navigation propagates only recognized filter keys, avoiding conflicts with Flask URL generation.
- Offline checkmarks no longer report success when browser storage rejects the write. Existing queued changes are updated rather than bypassed by a newer action in the same browser tab. Offline synchronization uses a timeout only when supported by the browser.
- Saved filter preferences are scoped to the installation and user. Existing browser filter preferences may reset once after upgrading; saved checkmarks are unaffected by this key change.
- Automatic backup failures caused by SQLite or filesystem errors are logged without crashing otherwise functional routes. The rolling backup remains due for retry.
- First-account administrator selection is serialized with registration, preventing concurrent first registrations from both receiving administrator status.
- The full-backup file limit remains 80 MB, with room for multipart form overhead. The error message describes the correct limits.
- README now references files that exist, and CI runs the new JavaScript regression checks.

## Verification

- Python unit tests: 57 passed; 27 skipped because Flask/Werkzeug are not installed. This includes four new Flask regression tests awaiting CI. The duplicate ZIP entry warning is from a deliberate invalid-archive test.
- JavaScript syntax and offline regression checks: passed in Node.js. These tests simulate a minimal browser, not a full visual browser.
- Python source compilation: passed.
- Bundle validation: 939 items, 887 mappings, 923 images; passed.
- Docker/Gunicorn and Raspberry Pi deployment: not verified in this environment. The original failure has not been reproduced without a symptom or logs.

## Deployment

Back up `/opt/acnh-tracker-data` before upgrading. Keep that existing data directory, and do not remove the persistent volume. Commit the updated project including hidden `.github` files and the bundled artwork to your repository. After a successful GitHub Actions build, re-pull and redeploy the image in Portainer. A restart alone will not pull the updated image. No database schema changes or forced resets were introduced.

## Filter drawer follow-up

- The collection form is hidden by the initial render-blocking stylesheet, before deferred JavaScript initializes the closed drawer. Its slide animation now only becomes visible on opening/closing, and hidden content cannot receive pointer input.
- The drawer is a viewport-height vertical scroll container; direct children cannot flex-shrink and expanded sections retain their natural height. Scrollbar space is reserved on desktop browsers that use classic scrollbars. Apply filters remains reachable by scrolling even at short viewport heights.
- A collection-only noscript stylesheet preserves the native GET form when JavaScript is disabled. If JavaScript is enabled but app.js fails to load, the drawer remains hidden; reloading the page is needed to recover.
- Browser regression: passed using headless Chromium with actual rendered templates, CSS and JavaScript in an isolated fixture. Tested initialization delayed until after the initial layout, 1280×800, 1000×350, 500×420 and 320×300 viewports, expanded sections, reaching Apply filters, fresh-page state, Escape, backdrop, close button and scripting-disabled fallback. Run `CHROMIUM_PATH=/usr/bin/chromium python scripts/test_filter_drawer_browser.py` with Playwright installed (or use its installed Chromium without CHROMIUM_PATH). The environment blocks live HTTP browser navigation; no live Flask/Windows/Portainer deployment was tested.
- Existing Python suite: 57 passed, 27 skipped (Flask unavailable); Node offline checks and JavaScript syntax validation passed. No database or catalog changes in this follow-up.
