# ACNH spreadsheet artwork library

[Browse the artwork by collection, item, style and variation](index/README.md).

Each assigned PNG uses the collectible's display name, variation and artwork style. A short suffix from its permanent asset ID distinguishes images and lets the importer recognize them after a name change. Large collections have alphabetical subfolders. Unassigned images use their workbook source filenames and source folders until a collectible is identified.

The [artwork manifest](../bundle/spreadsheet-artwork.json) maps each full asset ID to its repository path and original URL. The tracker also supports the original hash-based Docker cache. The repository PNGs are excluded from Docker builds.

See the [spreadsheet update instructions and source credits](../SPREADSHEET_UPDATE.md).
