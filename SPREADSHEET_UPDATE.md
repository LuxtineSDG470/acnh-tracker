# Spreadsheet catalog and artwork update

This update adds the normalized Editors' Copy data and a local image index. The supplied workbook is not needed at runtime. Credit: [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet), game images credited in the workbook to AeonSake; Nintendo retains its game intellectual property. See the original workbook's Read Me for full contributor credits.

## Install

Back up your existing persistent `/data` directory first. Replace the repository files with this release, commit/push, and let the existing GitHub Docker workflow build and validate it. Re-pull and redeploy the same Portainer stack; do not remove its persistent volume or bind mount. The app adds records and a preference column without changing original `(category,name)` identities. Existing checkmarks, timestamps, and artwork mappings remain in place. New collections are initially hidden; open Preferences to enable them. Search finds them even while hidden.

## Install and synchronize artwork

The authoritative images and their SHA-256 release manifest are in [the collection archive directory](bundle/artwork-groups/README.md). All ZIPs ship in Docker. The first start installs original images using their established filenames and reuses verified spreadsheet caches. Automatic synchronization checks GitHub for new releases. It verifies the complete ZIP before reading selected members and verifies each new image before activating the release.

To check GitHub immediately, run `docker exec --user 10001:10001 ACNH-Tracker python -m app.artwork_sync`. Add `--offline` to install the packaged release or repair the existing active release from verified local archives. The public repository and GitHub network access are needed for online updates. Offline installs use the persistent data volume and the ZIPs baked into the image.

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

For reviewed original artwork from a preparation workflow, apply the corresponding catalog and corrections and run `python scripts/package_artwork_groups.py --original-pack /path/to/artwork-pack.zip`. The legacy ZIP is a temporary authoring input. To reindex collection ZIPs edited directly, run `python scripts/package_artwork_groups.py`. Publish the manifest, updated ZIPs and catalog in the same reviewed Git commit. A change to an archive or member changes the release version.

Review the unmatched list and diff before publishing. The importer is additive; it does not remove catalog entries from persistent databases on source changes. The first release uses the workbook hash plus an importer version marker to apply the overlay once.
