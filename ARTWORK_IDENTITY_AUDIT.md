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

## Phase 2: source evidence and review queue

The original published release was reviewed at the source-mapping level. All 33 same-byte variation groups concern five furniture identities: Game-show stand (8), Merchandise table (4), Retro transportation stop (6), Reception counter (8), and Storefront (7). Seven cross-collectible groups were recorded separately. No identical-byte genuine/counterfeit groups were found; this does not establish visual correctness.

The versioned maintainer ledger records 40 source-reviewed groups with exact byte hash, asset identities, source references and variation mappings. It deliberately retains distinct identities; changed evidence reopens a review rather than silently applying an old decision. A visual decision requires an independent reference. No application state, checkmarks, timestamps, or artwork files are changed.

The 2,626 unassigned assets are triaged by source or legacy path: 1,382 character-related assets (houses, portraits, icons), 418 construction assets, 245 plant-stage/shop assets, 545 inventory or miscellaneous review candidates, and 36 legacy assets (23 recipe references and 13 support references). These are source-path classifications, not evidence that every individual asset should be excluded or mapped. Unknown source paths remain open for review.

The CI validation job now publishes a separate visual-review artifact with collision previews and side-by-side genuine/counterfeit comparisons for every available style pair (43 in the initial release). A normalized pixel difference and exact decoded-pixel equality are reported for triage, not used to merge identities or certify authenticity. The JSON catalog audit retains source-review status and stale ledger records. Review actual images against independent references before marking a group visually reviewed. All unflagged images still require semantic verification.


## Phase 3: genuine/counterfeit preview review (first pass)

Reviewed all 43 side-by-side comparison PNGs from [CI run 48125364189](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48125364189), artifact 16196963489, using enlarged crops of the released preview images. Compared visible distinguishing features with the [GameSpot guide](https://www.gamespot.com/articles/animal-crossing-redds-art-guide-how-to-tell-fake-a/1100-6476493/) and [Nookipedia forgery guide](https://nookipedia.com/wiki/Forgery/New_Horizons). The ledger contains individual observations, preview filenames and an exact signature over the name, style, ordered genuine and counterfeit asset IDs and byte hashes.

- 32 pairs: visually consistent with the expected distinguishing feature.
- 11 pairs: inspected but inconclusive (Amazing and Famous inventory icons; Beautiful, Mystic, Robust and Valiant statues; both Jolly and Solemn styles; Wistful inventory icon).
- No confirmed reversed assignments; no artwork, collectible keys or account data changed.

The audit attaches review evidence and reopens changed or swapped assignments automatically. The report distinguishes confirmed, inconclusive, pending and correction-required results; overall visual verification remains false. This verifies visible static differences only, not hidden surfaces or animated haunted states. A second focused pass should use full-resolution images or another viewing angle for the 11 inconclusive pairs. All genuine-only artwork and the remaining wider artwork inventory still need semantic review.


## Phase 3B: focused follow-up

The preceding CI and Docker publication succeeded. Reopened its [visual review artifact](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48131888372), artifact 16200790382. All 11 unresolved pairs were inspected again, using nearest-neighbor enlargement and aligned difference triage. The Jolly texture and icon show the missing torso artichoke; the Solemn texture shows the raised arm in the rear doorway; the Beautiful statue shows the necklace difference. These four pairs are now confirmed. The prior observations remain in the ledger. The two reference guides were checked again; difference images are diagnostics, not independent authenticity proof.

Current totals: **36 confirmed, 7 inconclusive, 0 confirmed reversals**. The remaining seven are inventory images for Amazing, Famous, Mystic, Robust, Solemn, Valiant and Wistful. Their specific visual features remain too small or are at an unsuitable angle. The original release ZIP was not directly accessible in this review environment; the comparison was made from the published CI preview images. Do not claim higher native resolution or an independent view was inspected.

Future CI review artifacts now include a focused subfolder containing unscaled decoded PNGs and bounded enlarged panels for unresolved pairs, with a contrast-enhanced difference only when dimensions match. The comparison JSON also records native dimensions. The images are not replacements for release assets and do not alter the catalog or progress. No confirmed mismatch requires a mapping change. Further review of the seven requires independently labeled reference icons or another view, and a native image may itself be low resolution.


## Phase 3C: native icons and cross-publisher corroboration

Phase 3B validation and Docker publication succeeded. Inspected all seven native image pairs and diagnostic panels in [CI run 48152575655](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48152575655), artifact 16209649217. All fourteen source icons are 128 × 128 pixels. Opened the separately labeled genuine and counterfeit Nookipedia icon files for all seven pairs. The Valiant statue's two visibly distinct silhouettes agree with their respective reference labels; this confirms its assignment without claiming the leg detail was directly resolved. The other six remain inconclusive by visual inspection. Nookipedia credits the ACNH Data Spreadsheet project for these icons, so the evidence is cross-publisher corroboration with shared upstream provenance, not independent game extraction.

Current ledger: **37 confirmed, 6 inconclusive, 0 confirmed reversals**. Native follow-up evidence and exact reference URLs are retained. Direct reference byte downloads were unavailable in the review environment. A new read-only CI diagnostic fetches the six remaining separately labeled icon pairs, compares decoded RGBA pixel hashes from the checksum-verified native exports, and reports exact expected, exact reversed, ambiguous identical, not exact, changed pair or unavailable. Transparent RGB noise is ignored; dimensions and visible pixels are preserved. The diagnostic does not rewrite the ledger or catalog, does not certify similar images, and does not block publication on external network errors. The resulting artifact must be reviewed before recording any new confirmations or corrections. No runtime artwork, keys, or progress changed.


## Phase 3D: final authenticity-pair reconciliation

Phase 3C validation and Docker publication passed. Downloaded the published [CI visual review artifact](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48154067939), artifact 16210509640. Its icon-reference-comparison.json reports six exact_expected results (Amazing, Famous, Mystic, Robust, Solemn, Wistful), with no reversals, unavailable references or ambiguities. Recomputed all twelve local decoded-pixel digests from the native PNGs and all six pair signatures from the audit JSON; they agree with the recorded separately labeled reference digests and signatures. Genuine and counterfeit digests differ within every pair.

All six results are now permanently recorded with run/artifact provenance, both local and reference pixel hashes, reference file hashes, dimensions, and labeled source URLs. Validation rejects malformed, reversed, identical, or mismatched reference evidence. A changed pair signature reopens its review. The audit distinguishes visual observations from exact labeled-reference matches.

**Phase 3 complete for the current 43 genuine/counterfeit style pairs: 37 visual observations and 6 exact labeled-reference confirmations; zero unresolved pairs and zero confirmed reversals.** The authenticity-pair completion flag is true for the reviewed release. Overall visual verification remains false. Nookipedia and the workbook share upstream provenance; exact pixel equality corroborates the assignments rather than independently proving the original game assets. Genuine-only images, hidden surfaces/animated states and the rest of the catalog remain outside this phase. No runtime artwork, collectible keys or progress changed. Next: Phase 4, review cross-collectible and variation collision groups without merging distinct identities.


## Phase 4A: cross-collectible collision disposition

Phase 3D CI and Docker publication passed. Inspected the seven collision preview PNGs from [CI run 48156562338](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48156562338), artifact 16214935261. The current release has six shared legacy Nook Miles category-icon groups covering exactly the 15 missing full postcards, and one Axe/Worn axe group covering two distinct tools. The published Nookipedia Nook Miles list distinguishes the achievements, and its tool records distinguish the Axe (100 uses) from the Worn axe (3 uses). These source references corroborate separate identities, not independent extraction or a pixel-level proof of both tool icons.

All seven collision dispositions now have evidence tied to the existing group signature, preview file SHA-256 and CI provenance. Six are intentionally hidden fallback groups; one is a shared tool icon. The audit reports these dispositions separately from visual verification, and changed group evidence reopens the review. Tests protect the missing-postcard inventory, collection/detail/search suppression of legacy icons, and independent checkmarks for shared-image items. No mappings, artwork bytes, keys, or account history changed. The 15 missing postcards remain missing; the axe image cannot distinguish the two tool identities. Phase 4B will review 33 variation collisions.


## Phase 4B: variation collision triage

Phase 4A validation and Docker publication passed. Inspected all 33 shared artwork group previews (group-008 through group-040) from [CI run 48158273931](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48158273931), artifact 16213857076. Compared the exact stored labels with the separate color and pattern grids on Nookipedia's five item pages. Those pages credit the ACNH Spreadsheet project, so they corroborate the labels, not independent game-image extraction.

| Furniture | Groups | Affected choices | Disposition |
|---|---:|---:|---|
| Game-show stand | 8 | 64 | Same primary color, distinct answer patterns |
| Reception counter | 8 | 24 | Same finish, distinct document patterns |
| Retro transportation stop | 6 | 18 | Same primary color, distinct advertisement patterns |
| Storefront | 7 | 14 | Same primary color, distinct signs |
| Merchandise table | 4 | 10 | Different base colors share curtain render; unresolved |

All 130 choices must retain separate permanent identities. The 29 same-primary groups have reviewed shared-preview dispositions, not pixel-level certification of the hidden pattern. The four Merchandise table groups share the same curtain pattern across different base colors, and the preview does not establish which underlying base color is correct. No speculative correction or artwork replacement was made. The ledger records every preview's SHA-256, source labels and provenance, and automatically reopens reviews on changed signatures. New regression tests cover all affected variation IDs and independent check/uncheck history. Triage is complete, but resolution and overall visual verification remain false. Next, investigate separately labeled Merchandise table reference renders, then move to Phase 4C non-identical image similarity.


## Phase 4B follow-up: Merchandise table presentation safeguard

Phase 4B CI and Docker publication passed. Reviewed the four unresolved signature-bound collision groups again and the [published Merchandise table customization reference](https://nookipedia.com/wiki/Item:Merchandise_table_(New_Horizons)). The reference documents four base colors and five curtain patterns; all 20 combinations remain legitimate. The ten labels in the four cross-color groups remain distinct. The page does not supply independently verified replacement pixels in the review environment. No replacement image was downloaded or validated, and no existing source mapping was changed.

The variation detail grid now conservatively suppresses a furniture preview when the published manifest has identical bytes for different primary labels in the same item and style, using the existing compound label convention. It can still select a distinct available alternative style. The ten affected Merchandise table choices remain visible and independently checkable with their complete labels and a compact "Preview ambiguous" notice. This uses the existing checksum-verified release manifest, not an extra downloaded index or a hard-coded blacklist. If a later release differentiates those hashes, the image is eligible to display again. Same-primary shared pattern previews remain as before. This is a presentation safeguard, not an assertion that the source artwork is repaired; the four groups remain unresolved in the audit. The base collectible image remains representative rather than variation-specific. Runtime code, tests and documentation only; no catalog, artwork archive, variation IDs, schema or ownership changes.


## Phase 4C1: non-identical-file similarity audit

Added a maintainer-only, read-only scan of the hydrated release. Every assigned asset is accounted for, and each unique byte hash is decoded once after archive/member verification. Exact decoded RGBA digests (including dimensions, excluding invisible RGB noise) are grouped across all categories and styles; equal file-byte hashes are not new similarity findings. A second pass uses 64-bit difference hashes with five disjoint bands to find candidates within Hamming distance four, then checks aspect ratio (10% tolerance) and mean RGB difference (3.5% on a common background). This is a conservative triage threshold, not a probability or identity guarantee.

The near pass compares different collectible keys or different labeled variations only within a matching category and image style. It does not search approximate cross-category or cross-style matches, unassigned assets, rotated/cropped equivalents, or all possible perceptual differences. The exact pass covers all assigned assets across styles. A two-million color-comparison budget explicitly reports incomplete near coverage if exhausted; exact indexing still covers every assigned asset. The full detected candidate list and all associated mappings, hashes, source URLs and dimensions are saved to JSON. Up to 60 bounded thumbnails are generated for visual triage; this preview limit does not truncate the JSON. Run after release hydration with:

```sh
python -m scripts.audit_artwork_similarity --output artwork-similarity.json --previews artwork-similarity
```

GitHub Actions publishes the report and previews as a separate artifact on non-PR runs. No runtime dependencies, database changes, mapping changes, automatic merges, or artwork replacements. Regression fixtures cover the band guarantee, exact pixel vs near matches, category/style scope, identity distinctions and budget reporting. The initial full-release results and performance must be checked in CI; no new findings are claimed until the artifact is reviewed. The four Merchandise table source collisions remain unresolved.


## Phase 4C2: first full scan and review prioritization

Both the Merchandise table presentation safeguard and initial similarity-audit CI/Docker publication succeeded. The [first similarity artifact](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48196095758) (16233812078; artwork-similarity.json SHA-256 463885f4a4d977cc5e2e974fdee702b1d4fa7aab7571fed568c6b1a702a046b5) covers 34,083 assigned assets / 33,556 distinct file hashes. Both declared scan scopes completed; 161,375 color comparisons of a two-million budget. There were **zero new identical decoded-pixel groups across distinct file hashes**, and 37,459 approximate pairs (4,931 cross-collectible; 32,528 labeled variations). These are candidate pairs, not errors or distinct affected items. The 2,626 unassigned assets remain excluded.

Inspected all 60 provided previews (the first 60 cross-collectible pairs in the original score ordering). The dominant patterns were shared critter cages/aquariums (25), Nook Miles card designs (8), similar tool/food models (10), similar clothing (5), small critter illustrations (6), similar rugs (4), and concrete/marble pillars (2). The thumbnails showed visible similarities and differences, not confirmed incorrect assignments. No source replacement is justified by these previews; they are downscaled to 32 pixels and cannot independently certify labels. In particular, small sprites on a large transparent background appeared spuriously close.

The revised diagnostic retains the original candidate thresholds and full candidate list, adds a union-of-visible-alpha foreground color difference and visible coverage, ranks candidates by foreground difference rather than blank-padding-diluted difference, and stratifies the limited preview selection across category/style and context. Previews are now generated from the checksum-verified native image members, cropped only to remove transparent margins for inspection, with a JSON manifest of the actual preview pairs. Context tags are prioritization hints, never exclusions or correctness decisions. No runtime behavior, image assets, keys, or ownership changes. New tests cover foreground padding and diversity of the preview selection. Next: inspect the revised prioritized evidence and investigate specific suspicious pairs, rather than manually reviewing all 37,459 pairs as if each were a defect. The four Merchandise table source collisions and broader artwork verification remain unresolved.


## Phase 4C3: prioritized comparison review and near-identical preview safeguard

The revised [CI similarity artifact](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48198881212) (16233844481, report SHA-256 bf9dec6cfd11ad0ffddc5726ffd6e79eb1a366ed7df117e831c76e2495bce80c) completed both declared scopes: 34,083 assigned assets, 33,556 distinct file hashes, 161,375 near comparisons, zero new exact decoded-pixel groups, 37,459 near pairs. Context counts: 4,487 other cross-collectible, 389 critter-container, 55 achievement-postcard, 32,528 variation pairs.

Inspected all 60 native preview panels: 38 other cross-collectible, 14 variation, six critter-container, two achievement-postcard pairs. Observed distinct art halves, creature silhouettes, sock logos, wreath colors, plants, plaque finishes, console cartridges, clothing patterns and other expected visual differences. Dream net/net (0017) and dream vaulting pole/vaulting pole (0046) look very similar; no mapping error established. Keep distinct tool identities. The Merchandise table comparisons 0025 and 0052 visibly share the blue and green curtain renders across base labels. The full numeric report additionally shows eight cross-base-color pairs for blue, green, yellow and stripes with zero dHash distance and foreground mean difference from 0.000003 to 0.000098. The added yellow and stripe candidates are supported by metrics, not individually inspected native panels. The four no-curtain variants are not included in this finding.

A new small release evidence file records all 16 curtain choices, exact asset IDs, labels and byte hashes, with provenance. The runtime uses those reviewed groups alongside the existing exact-file rule to suppress misleading near-identical previews in the detail grid; six additional thumbnails are affected. Evidence expires per member on changed bytes or labels, and at least two still-matching primary labels are required before the reviewed group can suppress anything. This is not a general perceptual threshold on the Pi and does not declare any source file incorrect. All 20 choices remain independently checkable. No archives, source mappings, variation identities, schema, or history changed. Four no-curtain previews remain eligible. The base-item image remains representative. The 60 panels are a limited prioritized review, not complete semantic certification of the 37,459 candidates. Four source collisions and missing differentiated replacement images remain outstanding.


## Unassigned artwork reconciliation, Phase 1: exact source lineage

The preceding CI and Docker publication passed ([run 48199949066](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48199949066)). Reopened the original workbook, SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0, and compared IMAGE formula URLs to the unassigned asset inventory in CI artifact 16235531650. The workbook contains 35,102 distinct approved source URLs; all 2,590 unassigned spreadsheet assets have exact source URL matches with 2,807 distinct named row/column references. No missing or unnamed references. The other 36 assets are original legacy files, not spreadsheet URLs.

| Sheet | Distinct unassigned assets |
|---|---:|
| Villagers | 1,251 |
| Special NPCs | 131 |
| Construction | 418 |
| Plants | 279 |
| Other | 511 |
| Total | 2,590 |

The source sheet counts are disjoint in this snapshot. Other contains 243 Etc-only images, 222 Plants-only, 37 Unnecessary-only, two each FossilUnknown, FieldWeedLight, HaniwaPiece and FieldVine, and one shared Etc/Unnecessary image. These are distinct asset counts, not collectible or source-row counts. Plant/Other artwork still needs reconciliation with mature garden keys, excluded source rows and possible material collections.

New audit stores the exact unassigned inventory and source-lineage reference digests and reports fresh row/column provenance when the fingerprinted workbook is explicitly supplied. Run `python scripts/audit_catalog.py --workbook "path/to/workbook.xlsx" --output catalog-audit.json`. CI without the workbook checks the reference inventory and reports that the source was not reopened; it does not claim fresh lineage verification. Tests cover exact URLs, shared references and missing source rows. Original source reference digests were computed from the uploaded workbook and latest CI inventory, not inferred from filenames. No runtime behavior, asset mappings, image archives, keys or ownership changed. Next: reconcile plant and Other references against existing collectible identities and scope dispositions, and review the 36 legacy paths separately. No assets are deleted.


## Unassigned artwork reconciliation, Phase 2: plant and miscellaneous dispositions

The preceding CI and Docker publication passed ([run 48202905249](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48202905249)). Reopened the fingerprinted workbook and compared its Plants and Other formula URLs with the CI inventory from artifact 16235531650. Reused the reviewed gardening token/alias and miscellaneous source-row dispositions. All 790 assets and 1,006 distinct source row/column references are classified, with 88 distinct existing garden keys referenced. These are source-linked supplementary references, not independently verified artwork pixels or automatic assignments.

| Disposition | Plants | Other | Total |
|---|---:|---:|---:|
| Existing garden reference | 276 | 209 | 485 |
| Optional collection candidate | 0 | 215 | 215 |
| Operational/precursor | 0 | 42 | 42 |
| Source-excluded | 0 | 37 | 37 |
| Mixed/shared reference | 0 | 6 | 6 |
| Generic pumpkin stage | 3 | 2 | 5 |
| Total | 279 | 511 | 790 |

Five mixed assets are shared generic flower seed bags, shrub starts or vegetable starts; the sixth is shared by the normal gold nugget and dream gold nugget explicitly marked Unnecessary. Preserve all references, including the excluded row, and never delete a shared asset based on one source tag. The 215 candidate assets are not 215 distinct collectible identities. The 485 single-target garden assets and the mixed seed/start references do not replace mature plant artwork or create extra checkmarks. The exact sorted row-level disposition digest is ee4993471bdcc02d045e72c129ada540536710e72db8e990d4635e50dcf918bd.

The full audit now emits plant/miscellaneous per-asset source dispositions and existing garden targets when supplied the original workbook. Normal CI checks the reference inventory and regression fixtures without claiming the workbook was reopened. Unknown source tags, new cross-sheet references and ambiguous shared targets remain explicit. No runtime artwork, archives, identities, schema, or progress changes. Next: review the 36 legacy assets and character/construction scope; actual supplementary image display and optional new collection choices require separate decisions.


## Unassigned artwork reconciliation, Phase 3: legacy path and duplicate review

Compared the 36 original unassigned paths in catalog audit artifact 16236303152 ([run 48202905249](https://github.com/LuxtineSDG470/acnh-tracker/actions/runs/48202905249)) against the full published manifest and current original/spreadsheet artwork mappings. Total size 887,618 uncompressed bytes. Two recipe paths have byte-identical mapped counterparts: recipe/Gold-boots.png -> recipe/Gold-armor-shoes.png (Gold-armor shoes), and recipe/Wooden-mosiac-wall.png -> recipe/Wooden-mosaic-wall.png (Wooden-mosaic wall). The other 21 recipe assets have distinct checksums across the manifest; similar names are not sufficient evidence of correct replacement. Of 13 support assets, blue-tile-dark.png and blue-tile-light.png are byte-identical; the remaining 11 (five flags, two extended tiles, missing.png, leif.png, tom-nook.png, zippy.png) are distinct. No direct literal dependency on these support filenames was found in the inspected main templates, CSS or JavaScript, but that does not establish exhaustive absence of dependencies.

Runtime seeding preserves existing catalog_images mappings, artwork synchronization resolves old paths by original_id, restore accepts saved catalog image paths and artwork files, and the item-artwork route uses the persisted mapping. A current package audit cannot establish that an existing installation or backup no longer references a legacy path. Preserve all 36 paths, including duplicates. Removing the three duplicate file copies would save at most 59,401 uncompressed bytes, before archive compression, and is not worth a compatibility risk. Added a separate read-only legacy inventory report, exact mapped-duplicate targets, per-asset checksums and sizes, and explicit no-deletion policy. New tests check evidence, inventory consistency and reference-release totals. The preceding plant/miscellaneous build was still running when this work began; this update does not claim its publication succeeded until verified. No runtime behavior, archives, mappings, schema, or collection history changed. Next: character and construction source scope; live installation dependency verification remains outstanding.


## Unassigned artwork reconciliation, Phase 4: character and construction scope

Reopened the original workbook (SHA-256 d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0). The three source sheets contain exactly 1,800 distinct approved image URLs and 1,801 named source references, matching the previous release lineage sheet counts. The exact sorted subset lineage digest is 9b670e3afaa2102ce21557d603d446151efc511a5cf80e2a6ce47285c0a894d8. Villagers: 417 each of icon, portrait and house images (417 rows). Special NPCs: 70 icons and 61 distinct portrait URLs (62 references; 74 rows, 65 distinct names). Timmy and Tommy share the NpcSpRcm portrait URL; retain both distinct source IDs. Construction: 418 source rows, 353 distinct names, 214 siding, 123 door, 33 mailbox, 32 roof, eight bridge and eight incline previews. Repeated names do not authorize merging source rows.

Added a read-only audit that checks exact source lineage against the release inventory when the fingerprinted workbook is supplied, records per-image roles, original source IDs, construction types, shared references and exact existing catalog source-ID overlaps. Related photo/poster names are only candidates, not identity matches or assignments. The integrated audit reports unique asset disposition coverage, counting only successfully reconciled sections and classified legacy paths. Without the workbook the report explicitly remains reference-only. No new collections, automatic mappings, image replacements, deletions, permanent ID changes or history changes. The workbook subset was inspected directly; full integrated execution against hydrated release archives is not verified in this environment. CI without the workbook does not establish a fresh full-source reconciliation. Overall visual verification and optional collection design remain open.

Four special NPC source rows have no approved IMAGE URL at all (Brewster, Lottie, Saharah and Wisp alternate rows). They are explicitly recorded as image-less source rows, not missing release assets or deleted identities. The remaining 70 NPC rows have approved image references. The audit distinguishes image-less rows from rows whose approved artwork was unexpectedly absent from the unassigned inventory.


## Complete release inventory reconciliation

The character/construction and image-less NPC updates passed validation and both Docker architectures (run 48225219799). Independently reopened the original workbook, confirmed its SHA-256, all 35,102 approved URL identities (sorted URL digest 02680d19442147f7b394e6a7a74460399d80b75ea37d440d0cb2e8e63da113d5), and the exact 1,800-asset character/construction lineage digest. The shared portrait and four image-less NPC IDs match the previous record.

The full catalog audit now emits one artwork_inventory record per release asset, with origin, archive/path, byte hash/size, all distinct current collectible/style/variant references, and any fresh source or legacy dispositions. It cross-checks the exact release/mapping/unassigned partitions, rejects orphan mappings, duplicate and foreign review assets, and counts a shared review asset once. A fingerprinted reference without a reopened workbook remains explicitly reference_only for the 2,590 spreadsheet dispositions; the 34,083 mapped and 36 classified original assets are directly accounted for. With the original workbook and matching release, all 36,709 assets must be accounted for or the audit fails. This is an inventory partition and source-disposition check, not a statement that all mappings depict the correct objects, that archives were read by this particular function, or that unassigned artwork is safe to remove. Existing archive checks remain separate. No runtime files, artwork, identifiers, schema or saved progress changed. Full integrated workbook+release execution and live Pi validation are still unverified locally. Regression fixtures exercise reference-only status, exact membership, shared references and orphan detection.


## Merchandise table follow-up: detail-page presentation consistency

The complete inventory audit passed CI (run 48311874719). Rechecked the [Nookipedia customization grid](https://nookipedia.com/wiki/Item:Merchandise_table_(New_Horizons)) and [GenACNH base-color listing](https://www.genacnh.com/item/merchandise-table). They corroborate four base labels (White, Black, Red, Wooden); Nookipedia lists all five curtain choices. Neither reference yielded independently verified replacement renders for the sixteen affected combinations in this review. No downloaded or generated replacement art is being claimed.

Found a separate presentation bypass: the detail checklist already hid hash-bound ambiguous renders, but the Game appearances gallery used unfiltered local variants, even with variation tracking disabled. Both detail surfaces now share the same ambiguity calculation. The gallery omits affected labeled entries and shows an explanation. For an ambiguous checklist entry, an available, non-ambiguous same-primary-label unpatterned item image can be shown as an explicitly labeled base-color-only reference. The full preview remains unavailable; the reference never becomes the variant asset and is not synthesized with a curtain. The regular representative base item card is unchanged. Tests exercise the current twenty choices, sixteen hidden full previews, four unpatterned gallery entries, same-color references and missing local images. All IDs, history, mappings, archives and ambiguity evidence remain unchanged; corrected bytes can reopen preview eligibility under the existing rules. Distinct replacement full artwork is still outstanding. No live installation testing was performed.
