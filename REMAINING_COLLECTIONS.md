# Remaining workbook collection audit

Source: the Editors' Copy – Data Spreadsheet for ACNH, credited to the [ACNH Data Spreadsheet contributors](https://tinyurl.com/acnh-sheet). The fingerprint and prior source counts are from [ACNH_3_AUDIT.md](ACNH_3_AUDIT.md). This revision did not reopen the original workbook, so the counts below are historical reference counts, not newly verified dispositions.

| Source sheet | Previously unmatched rows | Review policy |
|---|---:|---|
| Music | 3 | Hazure01/02/03 are internal entries, not named additional songs |
| Plants | 226 | Review each growth stage against existing species/color keys; do not add duplicates |
| Other | 329 | Review collectible/material status; 83 were previously reported as tagged Unnecessary |
| Construction | 418 | Separate island feature or construction scope |
| Villagers | 417 | Character roster, distinct from already collected photos/posters |
| Special NPCs | 74 | Character roster, not inventory items |
| Paradise Planning | 413 | Separate Happy Home Paradise scope |
| Seasons and Events | 128 | Calendar coverage, not inventory collectibles |
| Total | 2,008 | Source rows, not new collectibles |

The new audit preserves each unmatched source ID, name, tag, version, sheet, review disposition and reason. It rejects duplicate unmatched IDs and changes in the known snapshot's gap counts. Ambiguous records remain explicitly pending rather than being automatically excluded. A calendar or character review label does not assert that an existing feature covers every row.

To run against the exact original workbook:

```sh
python scripts/audit_catalog.py --workbook "Editors' Copy - Data Spreadsheet for ACNH.xlsx" --output catalog-audit.json
python -m unittest validation.spreadsheet.RemainingCollectionAuditTests
```

Without the workbook, the audit reports source_required and the prior gap counts. With the matching workbook, it reports the complete row-level triage under remaining_collections. Semantic review remains incomplete until the plant and miscellaneous item decisions are checked individually. No new collection or item is automatically created, no permanent keys change and no account state is modified.

Next: review the plant and miscellaneous candidate rows with their original workbook metadata and image references before any additions; then review scope for the character, construction, Paradise Planning and calendar records.
