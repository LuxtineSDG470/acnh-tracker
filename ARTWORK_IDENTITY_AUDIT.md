# Artwork identity audit

This is distinct from checksum verification. The published manifest and catalog mappings were compared directly, without opening image pixels.

Initial release snapshot: 36,709 total assets (35,102 spreadsheet, 1,607 original); 34,083 assigned; 2,590 spreadsheet assets and 36 original assets not directly assigned to collectible keys. Some original assets are support artwork; unassigned does not mean removable.

| Finding | Count |
|---|---:|
| Identical-byte groups | 564 |
| Assets in identical-byte groups | 1,300 |
| Single asset IDs assigned to multiple collectibles | 0 |
| Identical-byte groups spanning collectible keys | 7 |
| Of these, hidden legacy Nook Miles icon groups | 6 |
| Other cross-collectible groups requiring review | 1 |
| Identical-byte groups within a collectible/style spanning variation labels | 33 |

The seventh cross-key group is Axe / Worn axe. The source URLs are distinct (ToolAxe.png and ToolAxeFragile.png), and their workbook source IDs, game IDs and uses differ. They must remain separate collectibles even if their inventory artwork is identical. The six Miles groups are legacy icons already suppressed by the UI, not full postcards. Some variation collisions (e.g. Game-show stand answer states) can be intentional, but byte equality does not establish equivalence. No labels, keys, images or user progress are merged or deleted.

Generate a read-only JSON report and optionally visual review pages from local hydrated release archives:

```sh
python scripts/hydrate_artwork_release.py
python scripts/audit_artwork_identity.py --output artwork-identity.json --previews artwork-review
```

The JSON retains the source URLs, archive paths, original mappings, hashes, collectible identities and variation labels. It separately flags genuine/counterfeit artwork collisions. The full catalog audit includes this report. CI checks structural consistency and regression fixtures. Preview generation requires Pillow and local verified archives. It shows the shared image once with all affected labels; it does not automatically judge the depicted object. Manual review, pixel-level similarity analysis of non-identical images and verification against independent visual references remain outstanding. Source data and images: [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet), Nintendo; rendered Nook Miles postcards: [AC Miles](https://acmiles.com/).
