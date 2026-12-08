# ACNH 3.x completeness audit

Source: Editors' Copy – Data Spreadsheet for ACNH, credited to the [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet). Workbook SHA-256: `d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0`.

The original workbook was compared by Unique Entry ID, not image count or name alone. Its Version Added / Version columns contain 857 version 3.x source rows. Of those, 840 belong to currently tracked collections and are retained by 156 permanent collectible keys; every one has an artwork reference. The remaining 17 rows are five temporary or internal items tagged Unnecessary, four villager entries and eight Special NPC entries. The character records are not themselves collectible items; the new villagers' photographs and posters are already included. Character-related categories can be considered separately.

| Collection | Collectible keys | Workbook rows |
|---|---:|---:|
| cards | 2 | 2 |
| clothing | 40 | 40 |
| flooring | 6 | 6 |
| furniture | 79 | 735 |
| goods | 11 | 11 |
| miles | 3 | 3 |
| photos | 4 | 32 |
| posters | 4 | 4 |
| rugs | 1 | 1 |
| wallpaper | 6 | 6 |
| Total | 156 | 840 |

154 keys are labeled 3.0.0 and two are labeled 3.0.2. All 840 source-row IDs are represented. No new collectible identities or artwork downloads are necessary for this version-3 audit. The original tracker artwork mappings cover the three new Nook Miles achievements, but an artwork reference does not establish that the asset is the correct complete postcard. The separate postcard review remains pending.

## Remaining workbook scope

The full source-ID comparison found unrepresented rows in Music (3, named Hazure01/02/03), Plants (226 grouped plant stages), Other (329 rows, including 83 tagged Unnecessary), Construction (418), Villagers (417), Special NPCs (74), Paradise Planning (413), and Seasons and Events (128 calendar rows, not catalog collectibles). The Plants and Other sheets require a separate semantic audit before adding items; many rows represent materials, non-collectibles, duplicate life stages, or operational items. These counts are source rows, not additional collectible counts. No decision to add new collection types is made by this audit.

The [remaining collection audit](REMAINING_COLLECTIONS.md) now supplies read-only row-level triage and preserves unresolved candidates rather than treating all unmatched rows as new collectibles.

## Reproduction

```sh
python scripts/audit_catalog.py --workbook "Editors' Copy - Data Spreadsheet for ACNH.xlsx" --output catalog-audit.json
python -m unittest validation.spreadsheet.Version3AuditTests
```

CI checks the packaged reference digests without needing the private original workbook. A different workbook fingerprint is reported as unverified, not falsely represented as matching this snapshot. The optional workbook comparison reports each unmatched source record and validates the expected 3.x totals for this exact workbook. It does not query the live game, establish all items introduced after the source snapshot, verify artwork visual correctness, or prove every variation is separately trackable. No runtime database migration is introduced.
