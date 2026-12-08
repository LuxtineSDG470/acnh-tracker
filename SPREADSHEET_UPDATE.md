# Spreadsheet catalog and artwork update

This update adds the normalized Editors' Copy data and a local image index. The supplied workbook is not needed at runtime. Credit: [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet), game images credited in the workbook to AeonSake; Nintendo retains its game intellectual property. See the original workbook's Read Me for full contributor credits.

## Install

Back up your existing persistent `/data` directory first. Replace the repository files with this release, commit/push, and let the existing GitHub Docker workflow build and validate it. Re-pull and redeploy the same Portainer stack; do not remove its persistent volume or bind mount. The app adds records and a preference column without changing original `(category,name)` identities. Existing checkmarks, timestamps, and artwork mappings remain in place. New collections are initially hidden; open Preferences to enable them. Search finds them even while hidden.

## Install and synchronize artwork

The authoritative images and their SHA-256 release manifest are in [the collection archive directory](bundle/artwork-groups/README.md). The ZIPs are published as GitHub Release Assets; Docker ships the manifest, not the ZIPs. The application starts with its catalog even before artwork is ready. The background synchronizer obtains the pinned release assets and reuses verified local images. Automatic synchronization checks the manifest on GitHub main and verifies that it matches the versioned published release. It verifies the complete ZIP before reading selected members and verifies each new image before activating the release.

To check GitHub immediately, run `docker exec --user 10001:10001 ACNH-Tracker python -m app.artwork_sync`. Add `--offline` to install the packaged release or repair the existing active release from verified local archives. The public repository and GitHub network access are needed for online updates. Offline installs use the persistent data volume and previously cached images or manually preloaded ZIPs. For a disconnected first installation, on an internet-connected checkout run `python scripts/hydrate_artwork_release.py --cache /path/to/preload` and copy that directory's contents to `/data/.artwork-library/archives/` before starting the container with `ACNH_AUTO_ARTWORK=0`.

## Data scope

7,180 records (1,571 originals + 5,609 additional base names), 21 collections. Spreadsheet matched 1,568 original items; Glowing moss, Vines, Weeds retain original data. Existing schedules and populated metadata are kept conservatively; exact source metadata is retained in the `spreadsheet` metadata object. Catch prerequisites and additional descriptions are enriched. Variations are images only, not additional checkmarks. Seasonal reward identity reconciliation, broader source field reconciliation, separate variant collection, further game data categories, artwork download verification and full Nook Miles postcards remain future work. Original Nook Miles pack has 15 fallback icons, 84 missing postcards.

To regenerate from an updated workbook:

```sh
python scripts/import_spreadsheet.py "Editors' Copy - Data Spreadsheet for ACNH.xlsx"
```

The importer keeps permanent spreadsheet image IDs and generates browse pages linking to their collection ZIPs. Images without an archive member are marked pending. Supply reviewed new or changed PNGs with their full asset-ID filenames or named filenames with the existing ID suffix:

```sh
python scripts/package_artwork_groups.py --images /path/to/reviewed-images
python scripts/name_spreadsheet_artwork.py
python scripts/verify_bundle.py
python -m unittest validation
```

For reviewed original artwork from a preparation workflow, apply the corresponding catalog and corrections and run `python scripts/package_artwork_groups.py --original-pack /path/to/artwork-pack.zip`. The legacy ZIP is a temporary authoring input. To reindex collection ZIPs edited directly, run `python scripts/package_artwork_groups.py`. Hydrate the existing release with `python scripts/hydrate_artwork_release.py` before editing archives. Publish the new verified ZIPs as a versioned release first, then publish its manifest and catalog together in a reviewed Git commit. The release tag is `artwork-` followed by the first 16 characters of the manifest version; asset names replace `/` with `--`. To publish using the existing **Publish verified artwork release** workflow, use a temporary authoring branch containing all verified ZIPs (force-add the ZIPs on that branch only), dispatch the workflow for that branch, and confirm that the release is published. Commit only the updated manifest, catalog and regenerated browse indexes to main. Do not delete previous releases needed by installed versions. A change to an archive or member changes the release version.

Review the unmatched list and diff before publishing. The importer is additive; it does not remove catalog entries from persistent databases on source changes. The first release uses the workbook hash plus an importer version marker to apply the overlay once.

### Reconciliation policy 0.1

The installer uses a content-versioned reconciliation policy; all 7,180 existing keys are retained, including the three baseline-only gardening entries. The audit compares the normalized workbook overlay, curated corrections and asset manifest. It distinguishes missing values and conflicting source fields, preserves curated specialist information, and records the effective choice. No unassigned artwork is guessed. The original workbook is needed to audit fields not retained in the normalized overlay (for example buy prices, source rows discarded by grouping, and independent variation labels). The audit does not establish that every ACNH 3.0 item is represented. Run `python scripts/audit_catalog.py --output catalog-audit.json`.


### Reconciliation policy 0.2: workbook evidence

The original workbook fingerprint was verified against the packaged overlay. All 76 message-card records now include their workbook purchase values (including NFS), release versions and applicable date ranges. The detail page shows source values, not inferred availability. A date range is not a guarantee that a card can be purchased; NFS remains distinct from a zero price. Collectible keys, artwork IDs, checkmarks and collection dates are unchanged.

The importer now retains distinct values for useful source columns across grouped rows and supports a metadata-only refresh:

```sh
python scripts/import_spreadsheet.py "Editors' Copy - Data Spreadsheet for ACNH.xlsx" --metadata-only --source-inventory workbook-inventory.json
python scripts/audit_catalog.py
python -m unittest validation
```

This refresh refuses a different workbook fingerprint or changed key inventory. It does not rewrite artwork indexes, prices or positions. The optional inventory records every named row and non-image source field for authoring review, including untracked sheets. Review it locally; it is not required at runtime. A full refresh of the other collections still requires running this command with the original workbook and reviewing its output before publishing the regenerated overlay. Distinct values are preserved without asserting a particular variant's price or acquisition for all variants.


### Full workbook details schema 1

The metadata-only importer retains additional furnishing, clothing, source identity, variant, and achievement fields and uses cached non-image formula values rather than formula text. The complete regenerated overlay has a `workbook_details_schema: 1` marker. Runtime and audit validation require every matched record in this schema to have its source row identity and nonempty, literal source values. Legacy partial overlays remain supported until the full dataset is published.

Distinct source values are evidence, not a per-variation mapping. The schema does not add checkmarks, alter permanent storage keys, or assign source prices to user-owned variants. The three baseline-only garden records remain in the catalog. The full overlay is generated from the exact supplied workbook; publish it by replacing only `bundle/spreadsheet-catalog.json`. No artwork index regeneration is required. The content digest automatically triggers the existing reconciliation when that file changes.
