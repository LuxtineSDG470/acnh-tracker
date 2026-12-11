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

## Exact workbook verification and gardening review

The reattached workbook was read directly and its SHA-256 matches the original snapshot. There are 312 Plants source rows: 86 mature plants, 223 growth stages assignable to an existing species/color, and three generic pumpkin growth stages without a determined color. The 86 mature IDs and 226 stage IDs have independent source digests in the audit. The 89 existing gardening keys include the 86 mature types plus weeds, vines and glowing moss. The Other sheet has 329 rows: 83 Unnecessary, 122 Etc, 120 Plants, and one each for fossil, glowing moss, gyroid fragment and vine. Five mushroom types are distinct gathering candidates; they are not additional growable plant species. Harvests, starts and seeds are linked to existing garden keys without adding duplicate checkmarks. Miscellaneous materials and consumables remain candidates for a separate scope, not silently discarded. Character, construction, Paradise Planning and calendar coverage remain separate review topics. This release makes no runtime catalog changes. The original workbook is not committed; CI verifies the mature plant ID digest and semantic matching examples. A full --workbook run verifies the remaining source IDs and all stage mappings.

## Character, construction and calendar source inventory

The attached workbook was reopened and its SHA-256 verified. Construction contains 418 source rows (353 distinct names): 214 siding, 123 doors, 33 mailboxes, 32 roofs, 8 bridges and 8 inclines. Repeated names are not safe identities. Villagers contains 417 distinct names; Special NPCs contains 74 rows for 65 names, with repeated appearances for nine names. All 417 villager names have a correspondingly named photo and poster in the source sheets. The NPC exact-name comparison has four photo gaps (Cornimer, Gullivarrr, Timmy, Tommy) and two poster gaps (Cornimer, Gullivarrr); aliases and joint items require separate verification rather than invented additions. Paradise Planning contains 413 distinct requests, all with a matching villager name; Cece, Mineru, Tulin and Viché have no request in this workbook. The 128 calendar rows break down into 59 Nook Shopping events, 22 special events, 12 zodiac seasons, 12 basegame events, 8 calendar seasons, 8 crafting seasons and 7 blooming seasons. This is an inventory audit, not proof that all event dates or character images match. Source ID digests and scope counts are checked by a full workbook audit. No new collection types are enabled in this update.

## Miscellaneous source-row decisions

Reopened the matching workbook (SHA-256 `d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0`). All 122 Etc rows are classified by exact case-insensitive name, including 16 distinct present source IDs; no unclassified Etc names remain. Per-group source-ID digests were computed directly from the workbook. The same workbook contains 116 plant-related harvest/start/seed rows linked to existing gardening types (including vines and glowing moss), five mushroom types, one unidentified-color pumpkin start, two unidentified fossil/gyroid precursors and 83 Unnecessary rows.

| Proposed disposition | Source rows |
|---|---:|
| Existing gardening identity | 116 |
| Workbook Unnecessary | 83 |
| Gathering/crafting materials | 59 |
| Wrapping supplies | 20 |
| Operational/precursor items | 21 |
| Food supplies | 8 |
| Utility supplies | 8 |
| Exchange items | 6 |
| Mushrooms | 5 |
| Phone cases | 2 |
| Generic pumpkin start | 1 |
| Total | 329 |

These are review decisions, not assertions that every candidate is an appropriate new collection. Materials include reusable recipe ingredients and seasonal gatherables; consumables and currencies are separate candidates. No new checkmarks, names or database migrations are introduced. A full matching-workbook audit now checks per-disposition counts and Etc source-ID digests; CI checks classification uniqueness and candidate/operational separation. Calendar schedule verification and choices about optional collections remain open.

## Calendar review

All 128 calendar source rows are included in the civil-date reference projection, with Birthday intentionally unscheduled because the workbook supplies no fixed dates. See [EVENT_CALENDAR.md](EVENT_CALENDAR.md). The 2000–2060 reference covers both hemispheres and is enforced by the complete catalog audit and a regression test. This closes the date-reference preparation portion of the remaining collection audit; new character/construction/material collection scope remains a deliberate product decision, and game-hour and historical-availability verification are not claimed.

## Final current-scope source coverage audit

Reopened the attached, fingerprint-matching original workbook. All 40 data
sheets contain 28,606 named rows with globally unique source IDs; none are
missing an ID. The existing 21 collections retain 26,598 source IDs across
7,177 spreadsheet-matched keys, plus three baseline gardening keys. Each
category's complete source-ID and exact official-name inventory matches the
original workbook; all 35,102 permitted-host workbook image URLs also match
the indexed URL inventory. The remaining 2,008 rows are accounted for by the
eight gap sheets above. No current-scope source identity is missing.

The complete catalog audit now verifies independent SHA-256 reference digests
for every category's sorted source-ID/name pairs and all indexed source URLs
even in CI without the original workbook. With the workbook supplied it also
rejects duplicate source IDs, wrong official names and retained IDs absent from
the source, and verifies the full row-accounting equation. A changed workbook
requires a new independent reference review; the original file is not committed.

This completes the **current collection source identity inventory**. It does not
automatically approve new collections, independently verify each descriptive
metadata value or artwork pixel, or determine whether optional gathering,
construction, character and Happy Home Paradise tracking should be added.
Those remain separate product decisions. No runtime catalog records, existing
keys, artwork assignments or saved account state were changed.


## Optional collection expansion, phase 1: Villagers

The original workbook was reopened, and the SHA-256 matched the audited snapshot. All 417 Villagers rows have unique internal NPC filenames and three artwork URLs per row. 411 possessive poster names and corresponding PosterNpcNml filenames provide the exact roster relation; six Sanrio names (Toby, Chelsea, Étoile, Chai, Marty, Rilla) are explicit workbook exceptions because their posters use franchise names. Independently reconstructed the complete sorted [filename, exact name, icon asset ID, portrait asset ID, house asset ID] tuples from the poster sheet plus those six exceptions and compared every tuple to the Villagers sheet. All 417 matched, digest faf83ae79576246ba9286b990aece2fd5db4f76937f068bfb6743e6ffaf0cee7. The 35 species prefixes also match the source. No source IDs or images are fabricated; the new roster uses the stable internal filename as its new permanent storage key. The original Unique Entry IDs remain in the original source-lineage audit, not in the derived runtime records.

The new optional Villagers collection uses the existing checkmark, history, search, pagination, export/restore, and visibility machinery. Hidden by default; enable in Preferences under Characters. A checkmark means met, not current residency, friendship, or photo/poster ownership. Artwork is reused by exact existing asset ID, with icon, portrait and house styles. No new artwork bytes, original source mapping changes, or history migrations. The baseline 21-collection workbook audit retains its original scope and counts; a separate optional_villagers section checks all 417 roster tuples. Existing archive paths are intentionally retained. New optional rows are inserted only at application startup and full restore, not by the baseline spreadsheet importer. A changed source fingerprint requires maintainer reconciliation instead of guessing identities. Live Docker behavior and full CI have not yet been verified for this commit.

## Optional roster CI correction

The first villager build failed because three container checks counted only the baseline catalog, and the artwork-preference test assumed every category lived directly in the baseline artwork index. All three Docker checks now use a shared read-only verifier comparing exact expected keys (baseline plus verified optional roster), original mappings, optional display names and local artwork. It is intentionally a fresh-CI-installation check, not a repair or deletion tool for custom user databases. Style validation uses the unified collection artwork view. Docker smoke testing also checks villager artwork, checkmarks and history after restart while retaining the dashboard persistence assertion. No catalog records or artwork bytes are changed by this correction.


## Optional collection expansion, phase 2: island construction

Product scope decision: keep the optional Villagers roster, skip a separate Special NPC meeting checklist (photos, posters and visitor reminders already cover useful character tracking), and prioritize construction and materials. The attached original workbook matched the recorded SHA-256. Extracted the exact 16 Bridge/Incline rows, including permanent filename, exact name, buy price, category, Unique Entry ID, artwork URL, shared unlock source and game version. Independent sorted tuple digest: 27b685016edd5fd6a6c39493b032a10c345d0eb6cd1668fcd421eb8e785042f1. The pinned `bundle/construction-projects.json` uses those source records; no inferred prices or images.

Bridges & inclines is hidden by default and can be enabled under Preferences → Island. One binary checkmark per design means built at least once, not present on the island now. All sixteen image IDs are checked against the existing source index and release; no artwork repack or download is introduced. The 402 remaining house exterior choices (214 siding, 123 doors, 33 mailboxes, 32 roofs) remain a separate scope. Baseline source-accounting counts and archive mappings are unchanged; runtime optional catalog and shared installation verifier include the 16 new keys. All prior progress is retained. Full CI and live Docker validation remain pending.


## Optional collection expansion, phase 3: Special NPCs

User explicitly approved a separate Special NPC meeting checklist, superseding the earlier skip decision. Reopened the matching original workbook and extracted 74 exact source rows: name, NPC ID, Unique Entry ID, version, birthday, hobby, and icon/portrait URL stems. The sorted row digest is bcfef4d91278c4564f6dc03394cd123abeef48217359a5a88ce9e4258cb120f6. The pinned bundle/special-npcs.json retains all source rows, including the four alternate records without images. Nine same-name appearances are grouped into 65 checklist keys; differently named personas remain separate (Gulliver/Gullivarrr, K.K./DJ KK, Tortimer/Cornimer). The first pinned NPC ID is permanent; changed source snapshots require explicit review. 19 names have no recorded version and their ordinary encounter availability is not established. All 131 distinct image IDs already exist in the release; the shared Timmy/Tommy portrait is retained in the source ledger but not presented as Tommy's portrait. His distinct icon is used instead.

Hidden by default under Preferences → Characters. Each checkmark means met/encountered at least once, independent of photos, posters, visitors and villagers. Birthday, hobby and version fields are source-derived; applicable visitor notes reuse the existing visitor reference data, not inferred roles or a guarantee of a visit. No new image bytes, no previous keys changed. Shared clean-install verification includes all 65 new keys, and source audits retain their baseline scope. CI and live deployment require verification.


## Optional collection expansion, phase 4a: house exteriors

Reopened the original Construction workbook sheet (matching SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0). It contains 402 unique exterior filenames, 214 siding, 123 doors, 33 mailboxes, and 32 roofs. All 402 source buy prices are 5,000 Bells. Phase 4a includes exactly 65 roof/mailbox records: unique filename, name, type, cost, unlock source, game version, Unique Entry ID, and image URL. The sorted tuple digest 687a2dc123a80952152b3682504bf367d296577c858797fde9a663deb53c00ee pins the independently extracted workbook rows. The 337 door/siding designs remain pending. All 65 artwork IDs must exist in the existing spreadsheet index and release. No new artwork downloads or archive modifications.

House exteriors is hidden by default in Preferences → Island. Checkmarks represent used at least once, not current appearance. Each design gets a stable filename key, so future additions with repeated display names cannot overwrite history. Source unlock stages are displayed without inventing other prerequisites. Collection filtering, search, history, offline checkmarks, export, and old-export preservation use the existing shared system. Baseline source accounting remains separate; clean-install verification expects 7,743 runtime identities. Latest CI and live deployment remain pending.


## Optional collection expansion, phase 4b: doors

The original Construction sheet was reopened and its SHA-256 independently confirmed. All 123 Door rows have distinct filenames, source IDs, names, and image URLs. All list 5,000 Bells, 4th House Upgrade (Right Room), and game version 1.0.0. Exact URLs are derived from the independently confirmed filename-to-URL relation (HouseDoorIcon/<Filename>.png). Appended the complete source records to the same house-exteriors ledger. The combined 188-row digest is a5de2ec72c171ad1587f087d0c82fa066e365d95fff0ff45657c606ccbf9459c; the prior 65-row digest remains unchanged and has its own regression test. Group order appends doors after mailboxes and roofs, retaining earlier catalog positions. No change to prior collectible keys, user history or image archives. Existing clean-install and artwork verification now covers 7,866 runtime identities. The 214 siding rows remain pending. Latest CI and live deployment remain pending.


## Optional collection expansion, phase 4c: siding (complete source coverage)

Reopened the original Construction worksheet, confirmed workbook SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0, and extracted all 402 house-exterior records. The 214 Siding rows contain 149 distinct names, 214 distinct filenames, source IDs and artwork URLs. All list 5,000 Bells and 5th House Upgrade (2nd Floor). The 32 PA04 siding entries list 1.0.0; 182 others list 2.0.0. Four records retain their original Japanese name よくあるかべ; English naming or actual in-game availability is not inferred. Independently extracted sorted siding digest e569852abd42d213439e0b0ee3ab63706ddba59d5570265f25658a9b641044a4; complete exterior digest 268fc102b3dbe0fcc12741c00f27e6cb05ed8194ac39682a1f550d9ab7e9c1c4. The previous 188 source rows retain their pinned digest. Siding appends after the three existing groups without rewriting positions or progress. Repeated source names remain separate keys, with source-derived design references on cards and detail pages. Existing artwork and clean-install identity validation extend to all 402 records; regression checks cover exact source digest, artwork coverage, independent same-name checkmarks and previous record integrity. Runtime expected catalog count: 8,080. CI and deployment validation remain pending.


## Optional collection expansion, phase 5: gathering and crafting materials

Reopened the original workbook Other sheet and independently verified SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0. Selected the 59 previously reviewed gathering/crafting material candidates and five mushroom candidates, not the remaining miscellaneous consumables or operational objects. The exact projected rows (source ID, name, internal ID, inventory/storage URL stems, sell value, stack size, source, source notes, season/event, version and tag) have sorted digest 0fff586844e46fb35cc0e755c749f348cf17aea18e0c57909458bed1d1283856. All 64 have Buy=NFS and no shop image. Exact name comparison across other workbook sheets found rainbow feather in Recipes (recipe learning is separate) and young spring bamboo in Seasons and Events (calendar entry is separate). Runtime rejects overlaps with non-recipe retained item names. No additional garden identities or duplicate recipe checkmarks are created.

The optional Gathering & materials collection is hidden by default under Preferences → Island. The 64 new keys use stable numeric internal IDs with a material- prefix; a checkmark records acquisition at least once, not the quantity currently held. The card distinguishes sell value from buy price, includes stack limit, source and season/event where supplied, and supports inventory/storage styles using 128 existing artwork IDs. Group headings are a presentation choice, not source taxonomy. Existing source digest, clean-install verification and progress history are retained; new expected catalog count 8,144. Food supplies, wrapping, utilities, exchange items and phone cases remain outside this phase. Full CI and deployment remain pending.


## Optional collection expansion, phase 6a: Happy Home Paradise request completion

Reopened the original workbook and independently confirmed SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0. The Paradise Planning sheet contains 413 unique request rows; every filename and exact client name matched the 417-row Villagers sheet. The four excluded filenames are squ19 (Cece), squ20 (Viché), der12 (Mineru), brd20 (Tulin), which have no source request. The pinned `bundle/paradise-requests.json` contains the complete filename, request title and Unique Entry ID projection. Its sorted-row digest 8b448c2aeb67a5d89960072861d4074c280606dbc17d8abd373de1e965b2c5a4 was checked against the independently extracted workbook projection before publishing. Filename-only digest 452817e75c2f5419876bc50439df35a908c38269b6c9f601e6dec96700bc339f.

The optional Happy Home Paradise collection is hidden by default in Preferences. One request completion checkmark per client, independent of villager meeting status and photo/poster ownership; no special NPC vacation-home or facility records are invented. Reuse 826 verified villager icon/portrait assets; ordinary villager house artwork is intentionally not presented as the client's vacation home. Theme search uses the shared search-name function; species filter and existing history, export and offline checkmarks are retained. The client's name links to the existing Villagers detail page. The remaining thought bubble, song and furniture metadata fields are present in the workbook but not bundled in this phase. Full CI and live deployment are pending. Expected runtime catalog count: 8,557. No previous collectible or variation keys, archive mappings or account progress are modified.


## Optional collection expansion, phase 6b: complete Paradise Planning request details

Reopened the exact original workbook and confirmed its SHA-256. All 413 requests contain a thought bubble, song, furniture-ID list and matching furniture-name list. The complete sorted projection (Filename, Thought bubble, Song, Furniture List, Furniture Name List) is retained in `bundle/paradise-details.json`, with independent SHA-256 f2aba8b399e70221fbd66b88c1237f6551906cb6775adecbf89c475b088e2e19. It contains 1,159 requested-furniture references across 691 distinct internal IDs, with no conflicting ID-to-name pairs, and 107 distinct songs. All six intermediate data transfers and the final consolidated Git blob were matched to the workbook extraction checksums.

The existing 413 request keys and titles remain unchanged. Client detail pages now show the original thought bubble, song and requested furniture names; internal IDs stay in source metadata, not guessed links to similarly named collectibles. The main collection remains compact. Search includes the new fields. Startup enriches previously installed request metadata in place, retaining unrelated metadata, positions, permanent IDs, checkmarks and history; it writes only changed metadata and returns the original insertion count. The original request ledger and image mappings are unchanged. The clean-install verifier checks all new detail fields; the complete catalog audit checks source coverage and compares directly with the original workbook when supplied. To independently repeat the check: `python -m scripts.audit_paradise_details "Editors' Copy - Data Spreadsheet for ACNH.xlsx"`. Runtime count remains 8,557. No additional request completion records or artwork downloads. CI and live deployment remain pending.


## Optional collection expansion, phase 7: miscellaneous supplies

Reopened the original Other worksheet, matching SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0. Included exactly the 44 previously reviewed candidates (8 food, 8 utility, 6 exchange, 20 wrapping and 2 phone cases). All have unique internal IDs, Unique Entry IDs and two source image URLs. Source-derived row projection digest e50449a408bad81fcb3f488f20addc4fe6874727905f1bc33f9ea2e6a5870ce3. The source NA and blank fields are represented by empty strings. Checked exact source names across other workbook sheets: only eight Recipe overlaps, which represent learning rather than acquisition. Runtime rejects non-recipe retained names and gathering overlaps.

New optional Miscellaneous supplies collection, hidden by default under Preferences → Island. Permanent keys supply-<internal ID>; binary acquisition history only, never current inventory quantity or currency balance. Existing 88 inventory/storage artwork assets are reused. Fixed buy and sell values remain separate, exchange prices retain Bells, Nook Miles or Poki, and turnip source notes are retained without inventing a fixed buy/sell price. Promotion and seasonal availability are not guaranteed. The 83 Unnecessary rows, 21 operational/precursor rows and unidentified-color pumpkin start remain excluded from standalone checkmarks. All prior catalog identities, artwork archives and user progress are unchanged. Expected runtime catalog count 8,601. CI and live deployment remain pending.


## Current-scope reconciliation (after optional collection expansion)

The exact original workbook was reopened and its SHA-256 matched the pinned
source. Its 40 data sheets contain 28,606 named rows, each with a unique
nonempty source ID. Independently extracted source-ID/name/permanent-key
digests now protect all seven optional collection scopes. The original
baseline audit remains historical: its 2,008 separate review rows are not
2,008 missing collectibles.

| Current disposition of historical review rows | Source rows |
|---|---:|
| Optional collections (1,421 permanent keys) | 1,430 |
| Existing gardening identity (growth stage, seed or harvest) | 339 |
| Calendar reference, including unscheduled Birthday | 128 |
| Workbook Unnecessary | 83 |
| Operational or precursor item | 21 |
| Generic pumpkin stage without identified color | 4 |
| Internal unnamed music entry | 3 |
| Total | 2,008 |

The current tracker has 8,601 permanent catalog keys, with 28,028 source rows
directly represented in collections (26,598 baseline + 1,430 optional).
The other 578 rows have documented non-standalone dispositions. These counts
are not a claim that every individual artwork pixel, event hour or gameplay
availability has been independently verified. Nine alternate Special NPC
records share the corresponding NPC identity. The optional source mappings
are independently pinned by category; villager source IDs are joined by
exact filename/name only when the workbook is supplied. CI without a workbook
verifies the pinned reference, not a new source comparison.

The new current_collection_coverage section of the full audit validates
effective catalog keys, source-ID uniqueness across baseline and optional
collections, exact name/key mapping digests, and deduplicated runtime
spreadsheet artwork assignments. A matching --workbook run resolves every
historical review row to its current target or documented disposition;
unknown, duplicate or missing rows fail rather than silently disappearing.
Historical baseline and artwork inventory fields remain unchanged for
compatibility. No catalog keys, artwork assets or user progress are changed.
Full --workbook execution and latest CI validation remain pending.

Run: python scripts/audit_catalog.py --workbook "Editors' Copy - Data Spreadsheet for ACNH.xlsx" --output catalog-audit.json


## Reconciliation checksum correction and shared runtime registry

CI run 48590672886 failed in two tests and the catalog audit because the workbook projection used floating-point formatting for numeric Internal IDs. Reopened the original matching workbook and recomputed integer-form source keys for all 64 materials and 44 supplies. Both corrected digests independently match the previously committed source ledgers; no runtime key, data, or source record changed. The shared optional provider registry now drives startup, restore, visibility handling, artwork preferences/lookup, and audit/installation verification. Six insert-only providers use the same write helper; Paradise retains its distinct in-place metadata upgrade. Provider ordering and permanent identities remain unchanged. Added regression tests for registry coverage and repeat installation. Full CI and live deployment remain pending.


## Shared source validation (simplification phase 2)

CI run 48593745479 confirmed corrected current-coverage checksums and clean container validation. One test failed because it still accessed spreadsheet.villagers after the registry refactor; updated it to the shared provider lookup. Centralized pinned workbook fingerprint, ledger checksum verification, exact artwork URL identity checks, inventory/storage artwork assembly and retained non-recipe name lookup. All individual row counts, source digests, category constraints, distinct identity checks and NPC preview exceptions remain in place. No source ledgers, runtime keys or user records changed. Added negative validation tests. Latest CI and full private-workbook comparison remain pending.


## Shared installation and restore finalization (simplification phase 3)

Startup and authenticated full-backup restoration now use one ordered initialization function: database migrations, bundled seed, spreadsheet reconciliation, optional provider installation, then reward reconciliation. Previously a post-copy catalog upgrade failure could occur after restoration had discarded its rollback artwork; the restored accounts could also remain associated with the previous session key. Restore now runs the initializer and persistent session-secret replacement inside the existing rollback window. A failure during finalization restores the previous SQLite snapshot and artwork directory and leaves the prior session secret intact. This handles ordinary exceptions; it is not a cross-file crash-atomic transaction or a new multi-process locking mechanism. Existing backup validation, safety snapshots and successful session invalidation remain. Added fault-injection tests for the direct restore and authenticated route, plus initialization order/short-circuit tests. No catalog source records, permanent keys, schema definitions or release artwork modified. CI and live deployment pending.


## Collection view consolidation (simplification phase 4)

CI run 48645376051 passed the shared initialization and restore regression suite. Extracted collection facet discovery/selection, filter predicates, sorting, pagination limits and kind grouping into app/collection_view.py. Preserved original filter semantics (OR within a facet, AND across facets), query threshold, status and seasonal conditions, history sorting, page limits and configured group order. Cheap ownership, variation, facet and season predicates now run before fuzzy matching; group buckets are built in one pass over the displayed rows instead of five repeated template branches. The art and critter layouts retain their distinct behavior. Added focused tests for filter order and grouping/pagination; no visual redesign, permanent identity or database changes. Latest CI and live performance measurements pending.


## Shared browser checkmark controls and offline cache access (simplification phase 5)

CI run 48688162818 passed collection filtering and grouping validation. Base-item and variation checkmarks now share the button/input/ARIA update function; special completion labels remain explicit. Both ordinary form submissions and queued synchronization share a POST helper while retaining the previous timeout values and separate error handling. Snapshot reads and writes share category-batched traversal; failed filter refreshes no longer parse the same category cache once per visible card, and confirmed duplicate cards share one cache write. Existing storage prefixes, queue identities, request data, conflict checks, retry behavior and undo semantics are unchanged. Browser logic regression coverage includes action labels, accessibility state and a 924-card offline restore read count. No source ledgers, artwork or database changes. Latest CI and live Raspberry Pi measurements pending.


## Retire completed one-time postcard integration (simplification phase 6)

CI run 48692433778 passed the browser checkmark/cache changes. The current postcard audit contains 84 completed cards, 15 missing full postcards, and exact historical capture provenance (artifact 16179688486, commit e31414ee0645cf490a3539b4054c31ed2d75ceed). The old integration workflow could still be manually dispatched or automatically triggered on changes to its importer. It depended on a single historical capture and compared the entire captured catalog against the current catalog before publishing and activating a release. That is not a general-purpose updater and must not be replayed for later source revisions. Removed the completed workflow and its pinned importer, including the malformed historical diagnostics compatibility reader; replaced its one-off test with a retirement/provenance regression. Retained the strict current capture producer test, source identity/stamp checks, preparation and packaging tools, release manifest and provenance records. The old implementation is recoverable in Git history. Other documented maintenance tools, legacy ZIP paths, backup and progress migration support remain in scope; a complete dependency audit of every script was not completed. No production runtime, artwork, catalog or user data changed. Latest CI pending.


## Retire superseded DIY preparation workflow (simplification phase 7)

CI run 48695095455 passed the postcard retirement regression. The historical JSON recipe generator and manually dispatched expand-diy workflow predate the unified workbook. The complete 924-recipe baseline, 620 version-2 metadata patches, original artwork, and existing permanent keys remain. Removed only the superseded generator and workflow; shared name normalization, allowlisted bounded downloads and image conversion were moved unchanged into scripts/maintenance_source.py for the three remaining artwork maintenance tools. Updated their imports. The old producer-only tests were replaced with a direct versioned installation fixture exercising recipe-key preservation, price distinction, custom art, checkmarks, new entries and idempotent corrections. Existing full catalog and retired-Halloween migration tests remain. No runtime or bundle modifications. The prior JSON generator is available in Git history; future source additions require explicit workbook reconciliation. Further dependency audit and live Pi validation remain outstanding.


## Shared artwork maintenance staging (simplification phase 8)

The previous Docker workflow (48701967300) and Nook Miles preparation workflow (48701967435) passed. Gardening, music/gyroid and Nook Miles preparation now share one catalog loader and archive staging/validation routine. All original image bytes and source-specific match rules remain intact; duplicate new filenames or collisions with existing members fail before replacing output. The temporary pack and catalog are validated before exposing either final file; existing review output remains unchanged on validation failure (the two final replacements are not a cross-file atomic transaction). Source-name indexing for gardening and music/gyroids preserves ambiguous matches for rejection, and music/gyroid positions are indexed once. Added direct staging regression coverage and included shared maintenance dependencies in the postcard workflow path triggers. No release activation, new cards, runtime code, source ledgers, permanent identities or saved data changed. Latest CI and live deployment pending.


## Unified hexadecimal entity schema (architecture phase 1)

Both prior Docker and postcard preparation workflows passed (48703084654 and 48703084652). Added versioned classification and attribute projection covering all 28 existing collections plus seven reference classes. The fingerprinted original workbook was reopened: 40 named data sheets, 28,606 named rows. Workbook sheet routes are explicit; mixed Other, plant stages and construction rows require row-level reconciliation in later phases. Source flags distinguish known yes/no from absent or mixed values, month masks retain January-to-December meaning, and the seven exact fish habitat labels support overlapping properties. The read-only catalog audit and installed container verifier exercise encode/decode round-trips; no encoded values are persisted or used to replace runtime decisions yet. Existing permanent IDs, source ledgers, artwork and progress remain untouched. See ENTITY_SCHEMA.md for the format and limitations. CI pending.


## Shared category capability registry (architecture phase 2)

Previous CI 48706654971 passed. Consolidated all 28 collection definitions into entity_schema.COLLECTIONS with numeric codes and bitwise hidden/variation/optional flags. Catalog labels, icons, artwork preference styles, default visibility, critter selection, variation eligibility, workbook BASE/NEW mappings and grouped collection labels now derive from the shared schema. Preserved existing code assignments, order, source routes, provider interfaces and exact v1 wire encoding. Navigation order remains explicit, since it is independent of entity classification. Added order and provider parity tests. No source bundles, database schema, permanent identities or user records changed. Attribute encoding expansion, runtime filtering and live benchmarking remain pending.


## Versioned attribute expansion (architecture phase 3)

Previous CI 48713126481 failed two of 299 tests: the unified artwork registry incorrectly exposed Nook Miles as a generic artwork preference. AMD64 container validation passed; publication was skipped. Corrected the Miles registry entry to use no configurable styles, preserving the dedicated postcards, and added explicit preference regressions. Version 2 introduces wider presence masks and descriptor-driven attribute projection, retains exact v1 format, and extends the existing metadata profiles with creature rarity/catch prerequisites, fish shadow, recipe unlock count, numeric source fields, material/supply amounts and visitor windows. Added literal v1 wire compatibility and v2 mixed-value tests. The existing catalog and installation audits exercise v2 without changing database storage. Full workbook-row conversion, runtime filtering and measured code-size reduction remain pending. No source bundles, artwork or user records changed.


## Source-row hexadecimal projection (architecture phase 4)

Previous CI 48781780016 passed. Reopened the fingerprinted workbook and independently counted 28,606 named rows across 40 sheets, all with source IDs. Added source-row projection and exact-link audit using the existing workbook reconciliation; per-row variation facts are kept separate from aggregate collectible metadata, construction types and mixed Other dispositions are respected, and reference-only entities never create ownership records. CI without the workbook verifies retained baseline and optional source links (27,611) and explicitly does not claim fresh raw-row encoding. Full projection is generated by the existing audit command with --workbook, including a deterministic digest and per-row records. Added source identity/variant/reference regression tests. Full integrated workbook conversion has not yet been executed in the repository environment; the original workbook is not uploaded to GitHub. Latest CI pending. No runtime schema, artwork, permanent IDs or progress changed.


## Shared runtime seasonal projection (architecture phase 5)

Previous CI 48788375591 passed. The codec and runtime now use one cached 12-bit month conversion, shared seasonal edge masks, calendar badges, availability filter and consecutive remaining-month calculations. Dashboard rarity ranking derives from the schema enum. The collection route prepares displayed card schedules and badges after filtering/pagination. Invalid twelve-character month strings now behave consistently as unknown, rather than an apparently valid availability schedule. Exhaustive 4,096 x 12 string-oracle comparisons and runtime codec parity tests added. Cache is bounded to 4,096 patterns and independent of accounts, so restored data cannot reuse stale entity-specific values. Exact daily hours, all valid seasonal rules and wire formats remain unchanged. Full persisted encoded catalog, generic facet filtering and live benchmark remain pending; original workbook full-row conversion was not rerun this phase. Latest CI pending.


## Universal exact facet filtering (architecture phase 6)

Previous CI 48791161065 passed. Consolidated facet option discovery and selected-row filtering into request-local bitsets derived from the schema's seven exact presentation facets. Multiple selections within a field use OR and different fields use AND; labels, missing values and source lists retain their existing meaning. Detail lookups select the exact permanent key, and global search defers artwork/URL resolution until after its 100-result cap. Added independent 137-row mask parity and exact SQL lookup regression tests. No database or source-bundle changes; no permanent IDs, user history, artwork or wire formats changed. Full persistent encoded catalog, full workbook conversion execution, unified search indexing and live benchmark remain pending. Latest CI pending.


## Unified search preparation (architecture phase 7)

Previous CI 48792780247 passed. Shared searchable-field descriptors and casefolded term extraction now serve global and collection search; global-only aliases, substring/fuzzy semantics and stable tie order are retained. The global catalog scan uses one account-scoped SQL statement instead of 28, omitting unnecessary history joins and reusing the shared account/artwork query fragments. Event reward handling and the first-100 rendering cap remain unchanged. Added historical match/order parity, query-count, Unicode, ownership-isolation and live metadata update tests. No persistent search index or database migration, no source/identity/artwork/history changes. Full source conversion execution, schema-driven rendering, persistent encoded storage and live benchmarks remain pending. Latest CI pending.


## Schema-driven presentation (architecture phase 8)

Previous CI 48794994866 failed with 20 errors across 306 tests because the global catalog search supplied 30 SQL bindings for 29 placeholders. AMD64 container validation passed but publication was skipped. Corrected the extra uid binding; retained the one-query search and existing equivalence tests. The shared entity schema now supplies card metadata slots, summary field labels, recipe icons, fallback icons and collection action labels. Flask and standalone template tests use a shared registration helper. Existing special rendering, CSS, source fields and offline browser labels remain intact. Added all-category action and slot parity tests. No data or identity migrations. Full source conversion execution, persistent encoded storage, actual overall code-size reduction and live benchmark remain outstanding. Latest CI pending.


## Shared collection card processing (architecture phase 9)

Previous CI 48797969370 failed eight standalone template checks in two test modules; the global search binding regression was resolved and AMD64 validation passed. All eight direct card-template environments now use the same fixture and real presentation registration. The browser receives the authoritative category action-label map from the server; removed the JavaScript copy. Shared card availability preparation replaces duplicate collection/detail logic and combines visible-card preparation loops. Added route-to-browser label parity and selected-month/live-clock tests. The generic browser fallback remains for stale markup; a page refresh supplies the current special labels. No database, identity, artwork or history migrations. Full source conversion, compact persistent catalog and live performance validation remain pending. Latest CI pending.
