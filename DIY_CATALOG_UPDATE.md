# DIY catalog expansion and Docker smoke-test repair

## Immediate fix

The reported GitHub Actions `AssertionError` at line 16 of the authenticated Python heredoc is the old `Always Available` assertion. The template already renders `Available year-round`. This release aligns the test with the current template, adds assertion messages, and verifies every bundled artwork path. Container and test counts are derived from the bundled manifest so catalog expansion does not break the build simply because the number of records changed. The health, login, authenticated pages, check-off, restart and non-root checks remain enabled.

## Generate the expanded catalog

This ZIP still contains the previous 623 DIY entries and 571 DIY artwork mappings. The build environment that prepared it could inspect the public upstream JSON in the browser but could not download the complete raw file or image binaries. No fabricated data or artwork has been substituted. A separate manual workflow is included to perform the real download on a network-enabled GitHub runner.

1. Copy this updated repository into your local GitHub checkout (including `.github/workflows/`). Commit and push to `main`. Verify the normal **Test and publish Docker image** workflow.
2. On GitHub, open **Actions → Prepare complete DIY catalog and artwork → Run workflow** (main branch).
3. Once it succeeds, download its `acnh-expanded-diy-bundle` artifact. Read `diy-audit.json`, especially the unmatched legacy recipes, missing acquisition details, unknown crafted-item prices and remaining unmapped legacy artwork. The source must contain at least 924 recipes before the workflow accepts it.
4. Copy the artifact's `catalog.json`, `artwork-pack.zip`, and `diy-corrections.json` into the repository's `bundle/` folder, keeping the existing `catalog-corrections.json`. The audit JSON is optional documentation, not needed at runtime.
5. Commit/push again; the normal Docker workflow runs tests and builds the offline image. Redeploy after publishing succeeds. No new server, API key, or runtime internet access is required.

The workflow uses an explicit manual trigger and read-only repository access. It does not commit or publish changes automatically. If the source schema, count, artwork download, or validation fails, the workflow fails instead of distributing an incomplete bundle.

## Data policy

- Source: [Norviah/animal-crossing](https://github.com/Norviah/animal-crossing), derived from the community [Data Spreadsheet for Animal Crossing: New Horizons](https://docs.google.com/spreadsheets/d/13d_LAJPlxMa_DubPTuirkIV4DERBMXbrWQsmSh8ReK4/edit). The source's per-recipe image URL supplies a crafted-item icon (DIY or cooking), not a generic recipe-card placeholder. The raw source SHA-256 is recorded in the audit.
- Exact normalized names match old recipes, including capitalization, curly apostrophes, and trailing `x10` fence quantities. Existing database names, positions, checkmarks and user artwork remain unchanged. Unmatched old names are preserved and listed for review, so the resulting total may exceed the source count until aliases are resolved.
- Existing materials and acquisition information are updated from the source (preserving old acquisition sources when upstream has none). New recipes receive ingredients, sources, notes, recipe unlock counts and cooking categories where provided. Version 2 applies DIY metadata corrections once, independently of version 1 critter corrections. Custom artwork mappings are never overwritten.
- Existing bundled images are retained; source images are downloaded only for missing or new mappings. Existing artwork is not individually visually reverified. New images are decoded, checked for nonblank content, resized to at most 256 pixels, and bundled offline. Unknown crafted-item sell prices are left blank; the upstream recipe-card price is stored separately and is never displayed as a crafted-item sell price. Existing sell prices and dimensions are preserved; missing dimensions are not guessed.
- If a real recipe has missing data or a legacy name does not match, review the generated audit. The generator rejects duplicate names/IDs, too-small source catalogs, corrupt archives, invalid ingredients, and failed image downloads.
- The complete real-source import and Docker deployment were not executed in the environment preparing this ZIP. Tests use small synthetic source fixtures to verify matching and migration; no synthetic assets are included in the production bundle.

## Local alternative

With Python and internet access, run `python -m pip install Pillow` then `python scripts/expand_diy.py --output generated-diy`. You may also pass `--source-file /path/to/Recipes.json`. Follow steps 3–5 above. The script never changes the live bundle directly.
