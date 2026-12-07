# ACNH spreadsheet artwork library

**[Browse artwork by collectible name, variation and style](index/README.md)**

The 256 hexadecimal folders contain 35,102 original PNG files. Each filename is a SHA-256 identifier derived from the original image URL, not the image bytes or item name. The catalog manifest maps the identifiers to collectibles; a single asset may have multiple references. The human-readable index includes 32,512 assigned images and lists the 2,590 unassigned assets separately by source filename. No images were renamed, duplicated or re-encoded during consolidation.

The library is excluded from Docker build context. Existing `/data/spreadsheet-artwork` caches still use identical paths. The original spreadsheet and image source credits are documented in [SPREADSHEET_UPDATE.md](../SPREADSHEET_UPDATE.md).
