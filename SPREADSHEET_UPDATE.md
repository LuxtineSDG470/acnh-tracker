# Spreadsheet catalog and artwork update

This update adds the normalized Editors' Copy data and a local image index. The supplied workbook is not needed at runtime. Credit: [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet), game images credited in the workbook to AeonSake; Nintendo retains its game intellectual property. See the original workbook's Read Me for full contributor credits.

## Install

Back up your existing persistent `/data` directory first. Replace the repository files with this release, commit/push, and let the existing GitHub Docker workflow build and validate it. Re-pull and redeploy the same Portainer stack; do not remove its persistent volume or bind mount. The app adds records and a preference column without changing original `(category,name)` identities. Existing checkmarks, timestamps, and artwork mappings remain in place. New collections are initially hidden; open Preferences to enable them. Search finds them even while hidden.

## Download local artwork

The source workbook references external images rather than embedding them. This release includes the 35,102 URL index, not the new image bytes. Once the new container is deployed, run a small network test on the Docker host:

```sh
docker exec --user 10001:10001 ACNH-Tracker python /srv/tracker/scripts/fetch_spreadsheet_artwork.py --category art --limit 5
```

If successful, retrieve the art and critter images first:

```sh
docker exec --user 10001:10001 ACNH-Tracker python /srv/tracker/scripts/fetch_spreadsheet_artwork.py --category art --category fish --category bugs --category deepsea
```

Then retrieve images for all tracked categories (can take substantial disk space and time):

```sh
docker exec --user 10001:10001 ACNH-Tracker python /srv/tracker/scripts/fetch_spreadsheet_artwork.py
```

To include untracked workbook artwork as well, add `--all`. The script skips already cached images and can be rerun. It uses a small bounded pool and stops on repeated failures. Downloaded PNGs are stored in `/data/spreadsheet-artwork`, separate from the old art pack, and are reproducible rather than included in application backup exports. No CDN access is needed in normal web requests. Preferences offers original/automatic, inventory, Critterpedia, furniture and other available styles. Click an item name to browse its locally downloaded appearances. Art comparisons show actual genuine/counterfeit images when both are available; existing forgery clues remain.

## Data scope

7,180 records (1,571 originals + 5,609 additional base names), 21 collections. Spreadsheet matched 1,568 original items; Glowing moss, Vines, Weeds retain original data. Existing schedules and populated metadata are kept conservatively; exact source metadata is retained in the `spreadsheet` metadata object. Catch prerequisites and additional descriptions are enriched. Variations are images only, not additional checkmarks. Seasonal reward identity reconciliation, broader source field reconciliation, separate variant collection, further game data categories, artwork download verification and full Nook Miles postcards remain future work. Original Nook Miles pack has 15 fallback icons, 84 missing postcards.

To regenerate from an updated workbook:

```sh
python scripts/import_spreadsheet.py "Editors' Copy - Data Spreadsheet for ACNH.xlsx"
```

The importer regenerates the named PNG paths and GitHub browse pages when the checkout contains `spreadsheet-artwork/`. It renames local PNGs in place. Catalog entries with new image URLs appear as **PNG pending** until the image is available. To fill those entries in a checkout on Linux, run the following commands from the repository root:

```sh
python scripts/fetch_spreadsheet_artwork.py --data-dir . --all
python scripts/name_spreadsheet_artwork.py
```

The second command also rebuilds the names and browse pages offline from the current bundled catalog. The downloader recognizes existing named PNGs and writes missing assets in its usual hash-based layout. Its local status and lock files are runtime files. Installed Docker caches continue to use their existing asset IDs.

To rebuild the [collection ZIPs](bundle/artwork-groups/README.md) after an artwork update, run `python scripts/package_artwork_groups.py`. Each ZIP contains the available original bundle and spreadsheet images for its collection. Larger collections span multiple independently extractable ZIPs of up to 90 MiB. These archives are for browsing and distribution. The tracker uses `bundle/artwork-pack.zip` for installation.

Review the unmatched list and diff before publishing. The importer is additive; it does not remove catalog entries from persistent databases on source changes. The first release uses the workbook hash plus an importer version marker to apply the overlay once.
