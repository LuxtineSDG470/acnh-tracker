# Unified game-entity schema — version 1

Design objective: reduce repeated application logic with a single versioned
classification tree and schema-driven attribute projection. This is the
foundation, not a cutover of existing runtime behavior.

## Hexadecimal record

`AA B VV PP [payload]` (spaces only for illustration).

- AA: family and category, one hexadecimal digit each.
- B: category-specific subtype (0 = unknown/not applicable).
- VV: schema version (01).
- PP: field presence bitmask, in declared schema order, least significant
  bit first. An absent field must have zero payload, and decodes to null.
- Payload: fixed-width hexadecimal fields defined by the category profile.
  The current codec rejects unknown versions, reserved codes, invalid
  lengths, noncanonical absent values and out-of-range fields.

The code is **not an ID**. Two entities with identical classification and
attributes can have the same code. Never use it for ownership, artwork,
historical keys or source identity. A corrected classification changes
the derived code, not the permanent collectible.

## Root families

| Hex | Family | Active collection categories |
|---|---|---|
| 1 | Physical items | 11 furniture, 12 clothing, 13 goods, 14 supplies, 15 photos, 16 posters, 17 wallpaper, 18 flooring, 19 rugs, 1A fencing, 1B cards, 1C gyroid, 1D materials |
| 2 | Creatures | 21 fish, 22 bugs, 23 deepsea |
| 3 | Characters | 31 villagers, 32 special NPCs |
| 4 | Plants | 41 garden |
| 5 | Construction | 51 projects, 52 house exteriors |
| 6 | Recipes | 61 DIY |
| 7 | Events and activities | 74 Paradise requests; 71 calendar, 72 visitor activity, 73 daily activity references |
| 8 | Achievements | 81 Nook Miles; 82 golden tool goals |
| 9 | Music | 91 music |
| A | Reactions | A1 reactions |
| B | Fossils | B1 fossils |
| C | Artwork | C1 art |
| D | Reference records | D1 mixed Other sheet route, D2 reward reference, D3 variation reference |
| 0, E, F | Reserved | none |

The immutable v1 assignments are declared in app/entity_schema.py; new
assignments require explicit review. Subtype zero preserves unrecognized
values. Species needs two hex digits (35 species), rather than forcing 35
values into a 16-value nibble.

## Attribute semantics

All profiles contain two eight-bit source masks: known and value. Exact
unanimous Yes and No values determine known bits; mixed, missing, NA,
and named interactions remain unknown. For example, flags in order
DIY, Body Customize, Pattern Customize, Outdoor, Surface, Villager
Equippable, Season/Event Exclusive, Interact. A variant-specific Yes/No
mixture must not be described as false for the base collectible.

Fish habitat flags in order from least significant bit: sea, pier, river,
pond, clifftop, river mouth, rain required. The seven labels observed in
the source workbook have explicit mappings. Pier means sea + pier (03);
river mouth means river + mouth (24). Unrecognized effective runtime labels
stay null; do not use substring guesses. All creatures have separate
north and south 12-bit month masks; January is bit 0, December bit 11.
Exact daily time windows, catch prerequisites and descriptive text remain
unencoded. Bugs add a weather enum; deepsea adds a movement enum.
Villagers add a species enum; artwork adds the existing forgery boolean.

## Coverage and rollout

The attached source workbook SHA-256
d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0
was reopened and inspected. Its 40 data sheets have 28,606 named rows.
The routing registry covers all 40 sheet names, not all row classifications.
Mixed Other, plant growth stages, internal music, source exclusions and
construction subtypes require exact row-level projections later. Existing
runtime catalog coverage is 8,601 keys in 28 categories. The current full
catalog audit projects effective baseline metadata and optional provider
records; the installation verifier separately projects actual installed
metadata. Unit tests cover all classification prefixes, malformed codes,
presence bits, source flags, exact habitats and reference event/visitor
profiles. No new database table, API, UI behavior or ownership migration.

Next: complete category-specific attribute inventory, including reference
records and row-level source coverage; version and benchmark the derived
index; move filtering to shared predicates only after equivalence testing.
Then consolidate rendering and storage. Keep explicit raw source values,
exact schedule intervals, game-specific rules and all existing identities.

## Registry adoption (phase 2)

The ordered COLLECTIONS registry now supplies numeric category codes, visible
labels, icons, artwork style options, source sheet routes and bitwise category
capabilities. HIDDEN=1, VARIANTS=2 and OPTIONAL=4 are independent flags;
creature categories derive from family 2. Existing catalog order, preference
order, optional install order, subtype numbers, navigation grouping and workbook
import order are retained. Grouped collection labels derive from the same subtype
definitions. This removes duplicated declarations without changing the v1 wire
format. Optional provider-specific art validation remains independent. Runtime
attribute filtering, source-row conversion and encoding persistence are still
future work.

## Version 2: shared attribute projections (phase 3)

V1 remains readable and explicitly encodable. V2 uses AA B VV PPPP payload:
its four-hex-digit presence mask supports up to 16 fields. Field assignments
from V1 retain their semantics. The codec selects the profile by version and
category, then interprets declarative extraction descriptors (integer, source
integer, enum, map, boolean, month mask). No category-specific extraction
branches are needed. New fields include creature rarity and catch prerequisites,
fish shadow, recipe unlock count, exact unanimous workbook stack size, uses,
food power, HHA points and kit cost for item profiles, optional materials/supplies
stack and sell values, supply exchange price, and visitor start/end minutes.
Numeric source values are encoded only if all recorded values agree; nonnumeric,
mixed, out-of-range and unknown values remain absent. Currency and descriptive
metadata remain in source data; these codes do not substitute for them.
The underlying field inventory comes from existing importer and provider
metadata; the original workbook was not reopened for this phase. Raw rows
and variant-specific field coverage remain future work. The dedicated Miles
postcard path has no configurable generic artwork styles; corrected phase 2
registry regression. No runtime storage or filtering changes yet.

## Workbook row projection (phase 4)

The new scripts/entity_source.py uses the existing independently audited
source-identity reconciliation to join each workbook row to its permanent
collectible or reference disposition. It uses each row's own fields, not the
aggregate variant metadata. Construction routes distinguish projects and house
exteriors; the mixed Other sheet uses reviewed source dispositions and targets.
Unknown raw values stay absent. Artwork Genuine is retained separately from
the base-item forgery flag. Growth stages and internal/reference entities do
not create additional ownership keys. Source projections are deterministic
and include a SHA-256 digest of the sorted row/code/link inventory.

Run python scripts/audit_catalog.py --workbook /path/to/workbook.xlsx --output
/path/to/audit.json to generate the full per-source projection. CI without
the private workbook verifies 26,598 baseline source IDs plus 1,013 optional
ledger IDs (27,611 direct links); it explicitly reports zero fresh individual
row codes. The fingerprinted workbook has 28,606 named source rows across
40 sheets. Do not equate sheet routing or aggregate catalog codes with a full
executed source conversion. A fresh full audit with the original workbook is
required to certify all row links and codes. Raw labels outside V2 profiles
remain in the source; no source record or permanent key is deleted. No new
runtime database or storage changes. The next phase is a reusable runtime
projection and equivalence-tested filtering.

## Runtime seasonal bitmasks (phase 5)

The first runtime cutover shares the exact 12-bit month representation with
both versions of the entity codec. The display module supplies bounded cached
month conversion, rotating season-edge masks and consecutive-month counts.
Collection filtering, badges, daily schedule selection and dashboard rankings
use those primitives instead of independent string-position checks. January is
bit zero, December bit eleven. Unknown/invalid schedules remain distinct from
known zero and cannot be marked new or leaving; ordinary filters retain unknown
records. Previously malformed twelve-character strings could be interpreted as
valid by the collection filter even though badges rejected them. The dashboard
rarity ranks derive from the same schema enumeration. Card schedule and badge
preparation now occurs after filtering and pagination, not for rejected rows.
Exact minute windows and month-specific overrides remain unchanged, and the
browser receives its existing model. Exhaustive tests compare 4,096 annual
masks at all 12 positions to an independent string oracle, plus codec/runtime
and unknown-value integration tests. The reusable projection caches only the
bounded availability patterns, not whole catalog metadata or account state;
no persisted full encoded catalog or new database fields yet. No user data,
source ledgers, release artwork, permanent IDs or wire format changed.

## Exact attribute filtering (phase 6)

The shared schema defines the seven presentation facets and their scalar or
multi-value behavior. The collection view constructs available options and
request-local row membership bitsets together: within one facet OR, across
facets AND. Invalid requested labels remain ignored, including when all are
invalid; zero matching rows differs from no restriction. This preserves exact
labels (Sea is not Pier), source lists and unknown text, instead of assuming
that all distinct UI labels have the same compact physical flag. Candidate bits
are enumerated in catalog order; no persistent row IDs, user data or wire
format changes. Detail queries now select the exact catalog key instead of
scanning all category rows, and global search resolves artwork and URLs only
for its first 100 sorted results, preserving substring search and the Golden
rod alias. The full global search still reads every category; persistent search
indexing remains a later phase. Tests compare masks to independent row predicates
for 137 rows with mixed sources, invalid labels and zero results. No live Pi
benchmark yet.

## Shared catalog search (phase 7)

The entity registry supplies searchable scalar and list-valued fields plus the
historical global-only Golden rod alias. Collection fuzzy matching and global
substring matching share case-folded field extraction, preserving their
intentionally different matching modes. A single ordered SQL query replaces
28 category-specific global search queries and omits the history join; common
account/artwork joins are reused by both search and collection queries. The
category registry order, position and name preserve historical stable sort ties.
The query ignores unknown categories, retains live ownership, and sees metadata
changes immediately. Event reward lookup and the 100-result display cap are
unchanged. This is not a persisted search index: global search still parses each
catalog row once. No schema migration, cached account data or wire format change.
Regression tests compare exact historical match sets and order, casefolded
Unicode, aliases, fuzzy collection behavior, live updates and two accounts.

## Schema-driven card presentation (phase 8)

Fixed the phase 7 search regression: the CTE has one account placeholder
and 28 category placeholders, so search binds exactly 29 parameters.
Collection history joins still bind two account IDs in collection queries.
Card field slots, icon fallbacks, recipe icons and collection actions now
come from the entity schema registered in the Jinja environment. Dashboard
summary labels derive from the same card field descriptors; its field order
and diving fallback remain unchanged. Empty metadata slots and per-category
CSS track counts are preserved. Special authenticity, achievement, acquisition,
schedule, detail and variation behavior remains explicit. The offline browser
button-label map is retained for now; no browser storage changes. Regression
coverage renders all 28 categories in both ownership states and checks exact
slot counts and action labels. No database, source or wire format changes.

## Shared card runtime and browser presentation (phase 9)

Fixed the eight standalone Jinja test errors from phase 8 by using one test
fixture for all eight card-rendering environments, including the DIY and fossil
checks. The browser now consumes the same action-label map as server cards
through an escaped body data attribute, instead of maintaining its own category
map. Generic fallback labels remain for older markup without the attribute;
refresh a stale pre-update page if its special-category labels differ. Offline
queues, timestamps and ownership transitions are unchanged. Collection and
detail routes reuse a single availability preparation function, and visible
card decoration uses one loop. Selected-month badges and live catch windows
remain independent; when no month is selected the seasonal flag is explicitly
false as well. Special seasonal-hours notes retain their previous collection
behavior. Added server-to-browser label and calendar preparation regressions.
No wire format, database schema, source bundles or permanent IDs changed.

## Superseded runtime definitions (phase 10, first pass)

The collection template now uses the registered creature category tuple for all
three conditional branches. The standalone Chromium drawer fixture installs
those same schema globals. Search, collection and detail routes share one
card-image eligibility rule, retaining the legacy Miles icon exclusion and
preferred-artwork lookup. Grouped collection eligibility is calculated once.
Seasonal metadata now converts its month string once per availability lookup;
the original text helper retains the same canonical output and unknown state.
The entity audit packs the already projected attributes instead of projecting
them twice; version 1 profiles are built directly and copied once for version 2.
Added regression coverage for known zero, missing and malformed month values.
No compatibility keys, source records, database tables, artwork or offline
queues are changed. This is a targeted first cleanup pass, not an exhaustive
dead-code audit or full-workbook conversion.

## Shared browser filter contract (phase 11)

The browser no longer owns a literal list of collection categories or filter
fields. The canonical registry and FILTER_KEYS supply the early filter script
through an escaped JSON data attribute. Base and collection pages now share
one script tag; collection pages still execute synchronously before first paint.
The existing account-scoped storage keys, allowed query fields, URL matching,
explicit URL precedence and clock correction are retained. If a stale page
lacks the schema attribute, skip restoration without changing saved filters;
refresh to receive the current markup. Node fixtures verify new categories and
fields, invalid paths, missing schema and the existing navigation contract;
the Chromium fixture receives the same Python schema. No catalog, ownership,
artwork, offline checkmark queue or database changes.

## Shared metadata labels and regression repair (phase 12)

Phase 11's application job failed a source-text assertion that required the old
JavaScript variable and duplicated collection script tag. Replace those stale
assertions with an authenticated rendered-HTML test of the actual JSON schema,
account scope, single script tag and synchronous/deferred execution behavior.
Existing browser behavioral tests remain in place. The fish shadow display
labels and encoded ordinals now derive from the same mapping; regression tests
verify all nine legacy labels and codes independently. The card template reuses
its display name and derives expanded source categories from the shared registry.
Collection pagination evaluates its category predicate once. No permanent IDs,
wire formats, database or stored progress changes. Full workbook audit remains
unexecuted; CI and live performance must be verified independently.

## Unified recipe types and monthly hours (phase 13)

The eleven DIY subtype ordinals, display labels and icons derive from one
ordered registry, preserving both published code versions and every historical
label/icon association. Card and dashboard schedule projections share the
month-specific hours and mask calculation; each resolves the availability mask
once and dashboard hours are no longer assembled separately from its schedule.
Tests independently verify all historical recipe ordinals and labels, both
hemispheres, off-season overrides, missing hours and live catch status. No
ownership keys, raw metadata, database fields, artwork or browser data changed.
This pass consolidates definitions rather than introducing a persisted index.

## Compact entity payload and workbook inventory gate (phase 14)

The attached workbook was independently reopened using its OOXML source cells:
40 data sheets, 28,606 named rows and 28,606 distinct nonempty source IDs.
Its SHA-256 matches the pinned workbook exactly. The sorted JSON inventory of
[sheet, source ID, official name] has SHA-256
`a4919b2de448d7710964b49d47b3ea1bc9807a221199713af151269e807dde07`.
Full source projection now requires this inventory digest as well as the
existing source-link reconciliation. No workbook or source rows are published.
The local workbook runtime could not retrieve the repository bundles; the
full linked source conversion has not been executed in that runtime.

The compact codec packs two hex digits per byte, appending a zero low nibble
only for odd-length profiles. Decoding derives the exact length from category
and version and rejects noncanonical padding, malformed or extra bytes. Both
published schema versions remain unchanged. Catalog and full-workbook audits
now require a compact round-trip and report text/binary payload sizes separately.
This is not a SQLite migration or a measurement of total database savings.
To execute the complete linked source audit in a checkout with the original
workbook, run:

```sh
python scripts/audit_catalog.py --workbook /path/to/workbook.xlsx --output /path/to/audit.json
```

Raw metadata, catalog identities, artwork, saved progress and offline queues
are unchanged. Persistent encoded storage remains pending until this audit
and runtime equivalence are verified.

## Persistent compact catalog projection (phase 15)

Startup and full restore refresh a derived SQLite catalog_entity_index after
all catalog installers and reward reconciliation complete. The original
(category,name) remains the primary key; payload is a canonical binary code.
Every supported catalog row is reprojected from authoritative JSON, but only
changed or missing payloads are written and obsolete keys removed. This avoids
trusting stale restored payloads and is idempotent. Unknown custom categories
are not indexed. Invalid supported metadata fails the refresh atomically.
The container verification now compares every persisted payload with a fresh
projection and checks exact row and byte totals. Tests cover idempotence,
updates, removal, corrupt payload repair, rollback and untouched ownership.
No runtime filters read this derived table yet; no raw metadata is removed.
The index increases total database size until replacement of redundant fields
is separately validated. Full linked workbook conversion is still outstanding.

## Runtime indexed seasonal availability (phase 16)

Creature collection lists and details join the compact index by permanent key;
the Island Today model joins it in the same catalog query. The shared month
projection decodes validated current-version payloads through a bounded cache,
checks category and compares the canonical month text with authoritative
metadata before using the encoded mask. Missing rows, stale valid payloads,
malformed blobs, unknown fields and old versions fall back without changing
seasonal results. Non-creature collections keep the original route; all-month
filters avoid an unnecessary availability lookup. The index is not exposed
in the dashboard JSON. Tests cover the indexed path, missing/corrupt/stale
records, zero versus unknown, both hemispheres, filtering, badges, schedules,
and query/account preservation; container verification compares every creature
hemisphere projection. Raw data remains authoritative, and no speedup or disk
reduction is claimed without measurements. No ownership or artwork changes.

## Runtime indexed creature attributes (phase 17)

The compact decoder now validates and decodes a binary payload in one pass.
Seasonal availability and physical attribute consumers share a bounded cached
current-version projection. For supported creature profiles, habitat, weather,
movement, rarity, shadow and catch-count fields use encoded values only when
they agree with authoritative metadata. Fish shadow aliases resolve to the
historical display label; exact enum and habitat labels remain unchanged;
catch counts are accepted only when the original is an integer (zero is valid).
Formatted numeric strings, unknown labels, unrepresented fields, stale values
and invalid or historical payloads retain the original presentation. Island
Today uses the verified encoded rarity ordinal for recommendation ranking.
Collection and detail views share the same guarded metadata projection.
Container verification compares complete display and dashboard results to the
raw path for every creature and counts accepted fields; fixtures test exact
values, aliases, unknowns, corruption and old versions. No stored metadata or
identities are removed and no performance or storage savings are asserted.

## Runtime indexed subtype and additional display fields (phase 18)

All eight collectible subtype profiles use the same cached decoded entity
as creature fields; verified subtype labels are reused in presentation and
configured kind-group ordering. Collection, detail and event-recipe queries
retrieve payloads only for relevant categories. One guarded display-field
extractor also supports recipe unlock counts, villager species, art forgery,
and material/supply integers without changing their original types. Unknown,
stale, custom and legacy values retain the original behavior. Container
verification compares indexed and original presentation for every catalog row
and counts exact subtype/field projections. Tests cover all subtype labels,
configured grouping, false versus unknown, zero versus missing and fallback.
Raw metadata is still authoritative; this is not yet a database-size or
performance improvement. No identity, ownership or artwork changes.

## Source-bound seasonal authority and shared item hydration (phase 19)

A derived source stamp binds each exact metadata JSON string and canonical
binary payload using SHA-256. Existing index tables receive one additive
column and are refreshed in the existing transaction. Startup verifies and
repairs missing or changed stamps; no original metadata is rewritten. Collection
and dashboard creature readers validate the stamp once per row; a validated,
current-version payload is authoritative for seasonal masks without comparing
the raw month text on every use. Missing, changed or corrupt records retain
the guarded compatibility path. This is consistency protection, not a security
signature or a defense against a writer who can change both payload and stamp.
All collection, detail and event-recipe item hydration now shares one helper;
kind grouping uses the already normalized metadata rather than decoding a
second time. Container tests verify source stamps and trusted seasonal results
against original metadata. Migration/idempotence and stale/corrupt fallback
are independently covered. The stamp adds 32 bytes per indexed record; actual
SQLite space and request timings are not yet measured. Other attributes remain
guarded by exact field comparisons; no destructive metadata migration is made.

## Complete source and presentation inventory (phase 20)

The approved target is a single lossless typed encoding for every game entity,
source field, variation, asset reference, relationship and presentation rule.
The original workbook was reopened: 40 data sheets, 28,606 named rows,
352 distinct field labels across 1,325 column positions, 1,051,368 explicit
cells, 1,029,904 value/formula-bearing cells, and 35,422 formula cells including
180 shared-formula followers. The source fingerprint matches the pinned file.
The source-cell audit bypasses the selective legacy importer, records field
coverage, lexical types, formula presence and attributes, and hashes source
coordinates, cell values and style references. No actual source values or
workbook are published. Counts fail closed on the exact reference workbook.

Presentation inventory records template AST node counts, macros, blocks,
source hashes, static JS/CSS/JSON/SVG hashes and 12 current schema registries.
This is a migration census, not a conversion of all template semantics or
executable behavior. The existing card renderer and catalog remain unchanged.
Catalog audits include both inventories and explicitly distinguish absent
workbook from verified source coverage. Independently run the source audit with:

```sh
python -m scripts.audit_encoding_inventory --source-only --workbook /path/to/workbook.xlsx --output /path/to/inventory.json
```

Next: versioned typed values and append-only field/string dictionaries; then
lossless complete-row conversion (including formulas and original source labels),
relationships, assets and declarative presentation instructions. Preserve
existing permanent identities and account progress; do not drop original fields
until complete equality and runtime verification pass. Raw spreadsheet styles
and shared-formula resolution need explicit preservation during conversion.

## Universal typed value wire format (phase 21)

The ACV version 1 format is independent of the existing V1/V2 classification
wire. Header bytes are ACV followed by 01. Every value starts with a type byte.
00 null; 01 boolean (one byte); 02 unsigned and 03 negative magnitude
canonical base-128 varints; 04 finite exact decimal as length-prefixed text;
05 UTF-8 literal text; 0A counted list; 0B counted ordered object with UTF-8
keys; 0C ISO date; 0E length-prefixed binary; 0F extended (01 tuple,
02 finite IEEE-754 binary64). Lengths/counts use the same unsigned varint.
06–09 and 0D remain reserved for enumerations, bitmasks, entity/asset
references and intervals; dictionaries and typed reference registries follow.
Original source text, lexical numbers, formula attributes, lists and nulls can
all be represented losslessly without requiring any field allowlist. Absence
is represented by absence of an object key, not by null. Object order and
exact decimal scale, signed floating zero, Unicode, and tuple/list distinctions
are preserved. Reject unsupported types, malformed and noncanonical wire,
duplicate keys, invalid UTF-8, trailing data, excessive depth/size and nonfinite
numbers. Current integer range is signed magnitude up to 64 bits; larger
source lexical numbers remain exact strings. No runtime evaluation is involved.

Fresh-install verification round-trips every complete catalog row (including
all metadata, name, category, position and price). Presentation census also
round-trips all 12 existing registries through this format. Neither test
changes storage or renders from the new encoding. Raw workbook conversion,
shared dictionaries, semantic references and presentation rule conversion are
still separate tasks; no complete source coverage claim is made. Original
metadata, artwork, permanent IDs and user progress remain untouched.

## Shared append-only field and string dictionaries (phase 22)

ACV 01 remains readable and unchanged. ACV 02 uses an explicit dictionary:
a header contains field/string prefix lengths (canonical varints) and a
32-byte SHA-256 prefix fingerprint. Field IDs and string IDs are separate
one-based namespaces. Object keys use a varint ID, or zero followed by the
literal key. Extended tag 0F 03 carries a string ID. Other value types retain
the existing wire representation. Repeated text is dictionary-eligible; a
literal is used if its encoding is shorter. No normalization or case folding.
Dictionary snapshots are immutable, and an append operation preserves all
existing IDs (new keys/strings are sorted only among newly added values).
Older records decode with an extended dictionary when its exact referenced
prefix matches; missing dictionaries, wrong prefixes and invalid references
fail closed. The dictionary manifest itself round-trips through ACV 01.

Fresh-install verification constructs a dictionary from all complete catalog
rows, compares both encodings, and reports record bytes plus manifest bytes.
The presentation census likewise verifies dictionary encoding for its twelve
registries. These are independent audit dictionaries, not a persistent shared
registry or a completed workbook conversion. Actual storage savings depend on
repetition, reference widths and integrity-envelope overhead. No data migration,
identity change, raw metadata removal or card renderer conversion occurs here.

## Complete encoded workbook source package (phase 23)

Private maintainer command (do not commit the workbook or generated package):

```sh
python -m scripts.convert_encoded_source --workbook /path/to/workbook.xlsx --output /path/to/acnh-source.zip
python -m scripts.convert_encoded_source --workbook /path/to/workbook.xlsx --output /path/to/acnh-source.zip --verify-only
```

The converter checks the pinned workbook and complete source census, then
encodes every explicit cell in all data sheets, including headers, blank cells,
lexical source types/values, formula text and shared-formula attributes, style
indices, and original row/column coordinates. It includes the original style
definitions as binary data. Header column mappings preserve all source field
labels; named source rows must have unique source IDs. Shared field/string
IDs are stored in the package dictionary, with optional `--previous` to retain
prior dictionary IDs. ACV batches contain at most 128 records, and the manifest
binds the workbook fingerprint, full cell-inventory digest, counts, dictionary
checksum and every batch checksum. Before atomically publishing, the converter
reopens the package and compares decoded records and canonical bytes with the
original workbook. The verifier can be rerun independently. CI exercises a
synthetic source, formula followers, blanks, new fields, dictionary extension,
corruption, duplicate IDs and failed publication. The original workbook is not
published to CI. This is the game-data cell representation, not an XLSX clone:
workbook editing UI, rich-text run formatting, non-data sheets and unrelated
OOXML package parts are outside scope; formulas are preserved, not executed.
Source IDs remain separate from runtime collectible identities. No application
read path, ownership, artwork or original metadata is migrated yet.

## Typed entity relationships and variation identities (phase 24)

ACV tag 08 encodes a reference namespace byte and stable ID: 01 collectible
(existing acnh- hash, stored as 32 digest bytes), 02 variation (existing anchor
hash, stored as 32 digest bytes), 03 exact workbook source ID, 04 event key,
05 legacy reward name, 06 named set/series group (length-prefixed UTF-8).
These tags are append-only; previous payloads remain readable. Relationships
use numeric relation codes 01–0D, typed endpoints and original evidence.
The retained installed catalog projects exact source links and variation
registry rows including historical source IDs, anchors, current labels and
aliases; recipe ingredients/output, Paradise requests, seasonal associations,
curated event rewards and named set/series membership reuse existing catalog
rules. Name-based matches require one normalized exact eligible candidate;
ambiguous/missing targets are explicitly null, with candidates/evidence kept.
Source identities cannot silently move between collectible identities. CI
installation verification encodes/decodes all projected edges and reports
relation counts, unresolved links and ambiguous matches. This is an audit
projection, not persistent graph storage or a conversion of every private
workbook row relationship. It does not infer variant-level membership from
aggregated fields, create new ownership records, or change saved progress.
Phase 23 application and AMD64 container validation succeeded; its publishing
job failed on a registry authorization deadline, so publication is retried by
this new main commit rather than changing credentials or bypassing CI.

## Typed artwork inventory and mapping references (phase 25)

ACV tag 09 followed by 32 digest bytes represents the existing artwork ID.
It is independent of image content SHA-256, collectible IDs and variation
IDs. The audit projects every release asset, original legacy path or source
URL, archive location, byte size, checksum and manifest metadata. Every
original, spreadsheet and optional-collection mapping preserves its order,
style, variant label and all other entry fields. Active variation links use
exact current labels mapped to immutable historical anchors; untracked labels
remain source labels. Equal image hashes never merge asset IDs or variations.
Unmapped assets remain represented without inventing associations. CI checks
all projected values and wire bytes for exact round-trip, rejects unknown
assets and orphan mappings, requires complete active variation coverage and
compares asset totals against the release inventory. No artwork is moved,
removed, visually certified or read differently at runtime; this projection
is not yet persistent or the authority for card rendering.

## Encoded card presentation profiles (phase 26)

All 28 collection categories have ACV-encoded card profiles with their existing
classification code, a 15-bit feature mask, ordered metadata slots, actions,
placeholders, price/acquisition labels and catch nouns. Feature IDs 01–0F are
append-only. Common definitions include ordered plant, workbook and catch detail
fields, month labels and recipe icons. Component IDs 01–0F name the current
ordered structural sections for later renderer dispatch. The card template
consumes cached decoded profiles, replacing category tests with profile features
and consolidating the forgery slot into the common metadata renderer. Browser
action labels derive from the same decoded data. The wire definition is built
from the registered schema and checked at runtime; it is not yet a separately
persisted presentation package. Fixed HTML and specialist extras still require
shared rendering primitives; component IDs are an inventory, not a runtime
dispatch program. Other page templates, CSS and JavaScript remain in place.
Validation covers all categories, field order, labels and corrupt definitions.
Phase 25 passed all 342 application tests; 36,709 assets, 36,099 mapped assets
including optional collections and 22,204 active variations were verified.

## Numeric component dispatch (phase 27)

Presentation schema version 2 adds an ordered component sequence to every
encoded card profile. The shared card wrapper loops through that decoded
sequence and dispatches numeric component IDs 01–0F to the existing safe
HTML rendering primitives. Optional recipe icon, design reference, artwork
comparison and source-summary components are selected by the encoded feature
mask; common sections preserve their order, empty slots, and CSS classes.
Detail fields continue to honor the detail-mode flag. No source text is
interpreted as executable instructions or raw HTML. Definitions are validated
against the registered schema before dispatch. Tests exercise all categories
in list and detail mode, demonstrate order/omission controlled by a profile,
and reject invalid component sequences. The Phase 26 strict-template fixture
now supplies the required Nook Miles requirement field and artwork list.
This migration changes the card renderer, not every page, CSS, browser logic,
or the authoritative game-data storage. Specialist component internals still
contain rules to be consolidated; no claim of overall code reduction is made.

## Encoded collection queries (phase 28)

Query schema version 1 uses ACV values for the public filter contract, seven
facets and their scalar/list semantics, seven sort operations with numeric
field and direction identifiers, filter option labels, searchable fields,
nested text fields, global aliases, fuzzy threshold and grouping definitions.
The decoded registry supplies the actual Python search and facet processing,
sort dispatch, history selection, browser preference contract and collection
form options. Existing URL values, sort ties, name fallback, fuzzy collection
search versus exact global substring search, and user preferences are
preserved. The shared sort descriptors replace duplicate price sort paths and
literal history-sort rules. The catalog audit includes the encoded query
profile fingerprint; regression tests exercise all operations and invalid
profile rejection. This is not yet a persistent encoded search index or a
migration of the catalog rows; the existing JSON-backed global scan and
category-specific page logic remain. Phase 27 passed all release checks.

## Full runtime catalog equivalence gate (phase 29)

Fresh-install verification now builds the full catalog dictionary, serializes
and reconstructs it, then compares every decoded record against its original
canonical literal bytes, including unrecognized fields and exact types. The
same read-only audit drives both paths through current display metadata,
collection/global search projections, all facets, all seven sort operations,
kind groups, selected facet masks, status and variation filters, representative
fuzzy queries and every month/season/hemisphere combination for critters.
Every catalog row is rendered in list and detail mode through the actual card
macro with matching deterministic ownership/history/variation and source
artwork context. Card HTML must match exactly. The audit reports compared rows,
operations, dictionary sizes and a wire digest; a mismatch fails installation
verification. Tests check corrupted or semantically wrong records (including
false versus zero) and prove the database is unchanged. These checks compare
original versus decoded data using the current renderer, not historical
releases, real user accounts, physical image availability or a browser.
Private workbook-only records, complete relationship/artwork persistence,
authoritative storage cutover, backups and live performance remain pending.
Phase 28 passed all release checks.

## Persistent full-value catalog and reversible read transition (phase 30A)

After normal installers and reward reconciliation, the existing compact index
refresh transaction also builds `catalog_encoded_dictionary` and
`catalog_encoded_records`. All installed catalog rows, including custom rows,
are encoded with append-only shared dictionary IDs and exact JSON source
bindings. Every row is round-trip verified before commit; unchanged rows are
not rewritten, retired derived rows are removed and stale/corrupt projections
are repaired on refresh. A valid previous dictionary keeps its IDs; a damaged
manifest can be rebuilt from intact compatibility data. Dictionary and record
changes are atomic with the compact index. Startup and full restore share the
same initializer. No account tables, permanent identities or artwork change.
Collection, detail and event-recipe pages now prefer decoded full records
when the source binding, dictionary and row identity match. Missing, stale
or damaged values fall back to JSON. The migration gate compares persisted
records against originals and exercises the existing renderer and query paths.
Phase 29 passed all release checks: 8,601 installed rows, 17,202 card comparisons,
60,207 facet projections, 196 sort comparisons and 493 filter comparisons.
This is an additive, reversible transition; the original JSON still supports
installers, global search, dashboard and other consumers and remains the
recovery authority. Disk allocation temporarily increases. Full storage
cutover, private workbook-only data integration, relationship/artwork
persistence, removal of duplicate JSON and measured code reduction remain
pending. Do not delete compatibility data before those checks pass.

## Shared binary metadata reader (phase 30B)

Phase 30A passed application validation, AMD64 container checks and both
image publications. The shared CatalogReader now supplies one checked
ACV dictionary per scan/request and the same optional SQL join for global
search, alias resolution, creature dashboard, seasonal event associations,
recipe milestones and collection action redirects. Existing collection,
detail and event-recipe pages use the same reader. It handles legacy SQLite
fixtures and missing derived tables for the optional scans, and retains
source-bound JSON recovery for stale/corrupt records. The seasonal association
scan still uses the existing JSON array prefilter; no change to the eligible
set is intended. SQL ownership joins, exact identity resolution precedence,
search tie order and history writes remain unchanged. Regression tests prove
global search and alias resolution consume encoded values without JSON
fallback on valid records, and recover when the source or index changes.
Installers, audit projections and recovery JSON still exist; this is not
final deletion of compatibility storage or a claim that binary decoding is
faster than JSON. Relationship/artwork persistence and full cutover remain.

## Persistent reference sidecar (phase 30C)

Phase 30B's application test expected a single SQL statement in global search;
the legacy schema now needs one dictionary-table availability check plus the
single account-scoped catalog scan. The regression asserts both separately.
The previous AMD64 container validation passed, but publication was skipped.
Phase 30A measured 38,313,984 allocated SQLite bytes, close to the existing
40,000,000-byte database restore limit. Relationships and artwork mappings
therefore use a separate rebuildable `catalog-references.sqlite3` sidecar,
not a larger user backup. Build and verify with:

```sh
python -m app.reference_store --data-dir /data
python -m app.reference_store --data-dir /data --verify-only
```

The sidecar contains typed relationship edges, every release asset and every
mapping occurrence, indexed by exact typed subject, target and variation.
The source fingerprint binds the installed catalog, bundle inputs and rule
versions. Publication uses an atomic replacement after generation and SQLite
integrity checking. Independent verification compares every stored record and
checksum to a fresh projection. Stale indexes are rejected or rebuilt on
explicit request; duplicate artwork and unresolved links remain distinct.
Container CI builds and verifies it and verifies again after restart. The
lookup API is available to future runtime consumers. Ordinary Flask startup
and existing artwork retrieval do not yet require or build this sidecar;
this intentionally avoids adding substantial startup work and backup changes.
No user tables, artwork files or compatibility metadata are removed. The
next migration must integrate the lookup API with appropriate lifecycle and
fallback handling before eliminating the old paths.

## Runtime reference integration and compact portable backups (phase 30D1)

Phase 30C passed all release checks. The reference index contains 83,074
relationships, 36,709 assets and 36,925 mappings; its measured SQLite size is
72,617,984 bytes, separate from the 38,313,984-byte primary database.
Normal Flask startup now prepares the reference sidecar after catalog setup;
full restore revalidates it after successful restoration. Failure falls back
to bundled artwork without blocking account access. Tests can opt into
startup preparation with AUTO_REFERENCE_INDEX; ordinary test fixtures do not
rebuild the large sidecar. Collectible detail galleries retrieve typed artwork
mappings by collectible ID, retain optional-provider precedence, and compare
the full ordered entries against the bundled mapping before using them. This
intentional transition guard catches missing rows as well as bad checksums.
Physical artwork availability and reviewed preview ambiguity are still applied
by the same shared gallery function. Other artwork consumers retain the
original fast cached source; relationship queries are not yet migrated.
Portable complete ZIP exports now omit the three rebuildable primary catalog
projection tables from the SQLite snapshot and vacuum that private copy.
The original catalog and all account tables stay intact. Ordinary rolling,
manual database and rollback backups remain full snapshots; restoring a
portable ZIP rebuilds projections through existing initialization. This
removes redundant backup storage without changing the backup format or
raising restore limits. No live source data is deleted. Actual startup cost,
sidecar storage optimization, remaining runtime integration and production
code reduction still require measurement and further migration.

## Normalized reference indexes (phase 30D2)

Phase 30D1 passed release validation. Sidecar schema version 2 interns exact
ACV reference bytes in a single identity dictionary. Record endpoints and
lookup indexes use local SQLite integer keys rather than repeatedly storing
full reference bytes. Target and appearance indexes omit NULL entries.
The complete original typed payload and checksum remain unchanged. Verification
reconstructs and checks every endpoint and the entire identity dictionary;
local integer IDs are not permanent collectible or variation IDs. The version
and rule fingerprint automatically invalidate version 1 sidecars for atomic
rebuilding. Portable backups and account storage remain unchanged. Full-size
storage savings and Raspberry Pi startup performance require new measurements.

## Consolidated catalog projections (phase 30D3a)

Phase 30D2 passed all release checks. Its normalized reference sidecar measured
57,708,544 bytes versus 72,617,984 bytes previously (20.5% smaller), preserving
all 156,708 reference records. The separate `catalog_entity_index` table is now
retired. The existing full encoded catalog record holds both the ACV metadata
and compact hexadecimal classification, with independently checked source
bindings. A single transaction produces and verifies the replacement before
dropping the old derived table. Existing full catalogs gain the two nullable
classification columns; legacy backups and unclassified custom rows remain
supported. Collection/detail/dashboard SQL uses one encoded catalog join
rather than two. Classification and complete metadata equivalence checks,
corruption repair and transactional rollback remain covered. User tables and
compatibility JSON are not removed; SQLite may retain freed pages for reuse
until compaction. Portable backup code still recognizes the retired table to
support historical snapshots. Further authoritative JSON cutover and code
reduction require additional verification; no claim of complete migration.

## Shared optional collection installation (phase 30D3b)

Phase 30D3a passed all release checks, including 8,601 stored classifications.
The consolidated primary database measured 39,272,448 allocated bytes (up
from 38,313,984); eliminating the separate table did not reduce allocation.
Seven optional collection installers now share deterministic row generation,
source metadata construction where applicable, and the insert-only writer.
All keep their original public entry points, cached source validation,
collection keys, display labels, field order, prices and ordering rules.
Paradise retains its atomic enrichment of previously installed requests.
Shared material/supply metadata preserves zero prices and missing prices
separately. The common source loader removes repeated spreadsheet loading
boilerplate; source-specific ledger checks are not removed. Regression tests
cover row order, IDs, false/zero/null values and idempotent insertion.
This is code consolidation, not a source-data or user-progress migration.
Compatibility JSON and source-specific installer rules remain required until
an authoritative encoded storage migration has a separately verified upgrade
and rollback path. Live Raspberry Pi performance remains unmeasured.

## Reversible authoritative encoded storage (phase 30D4a)

Phase 30D3b passed release checks. Experimental opt-in environment variable
`ACNH_ENCODED_STORAGE=1` stores the complete ACV record directly in
`catalog_items.metadata` as a SQLite BLOB. The associated encoded projection
retains classification and source integrity stamps but its duplicate full
payload is empty. Conversion is transactional and verifies each original
record before removing text. A first-cutover SQLite safety backup is retained
at backups/pre-encoded-storage.sqlite3. Missing or damaged authoritative data
fails closed, rather than being replaced by an empty metadata object. Before
existing installers run, the initializer restores logically equivalent JSON
and rebuilds the catalog. Unsetting the opt-in reverts to normal storage on
restart. Complete portable backups hydrate JSON in their private snapshot
before removing derived tables; account and history tables are untouched.
Graph and seasonal runtime consumers support both representations. The bind
mount container validation explicitly opts in and checks the full catalog
and restart. No default installation is migrated yet. Actual database size,
startup overhead and CI results remain to be measured. Direct older-version
access to an encoded-mode live database is unsupported; use a portable ZIP
or restart with the opt-in disabled before downgrading. Whitespace in JSON
may change on hydration; logical values and field order are preserved.

## Verified encoded warm restart (phase 30D4b)

Phase 30D4a passed all release checks. The encoded-only container measured
9,228,288 primary SQLite bytes versus 39,272,448 in compatibility mode (76.5%
reduction). The reference sidecar remained 57,708,544 bytes. Unchanged encoded
restarts now reuse a verified catalog checkpoint rather than hydrating JSON,
reseeding, rebuilding binary records and compacting again. The checkpoint binds
all packaged JSON, application Python code, catalog rows, artwork mappings,
encoded dictionary and classification records, and import/correction ledgers.
Only slim manifest-only releases qualify. Catalog edits, source/code changes,
missing or inconsistent projections invalidate reuse; the normal migration
and verification path runs instead. Account state does not invalidate the
checkpoint; reward reconciliation and schema checks still run. Portable backups
omit the derived checkpoint. CI requires an actual encoded warm restart and
full installation verification; tests cover user progress, catalog changes,
corrupt stamps and legacy artwork bundles. The encoded mode remains opt-in.
This removes repeated work on unchanged restarts but does not replace the
text-based installers used for real catalog upgrades. Raspberry Pi timings
and new CI results remain unverified.

## Default encoded catalog and direct publication (phase 30D4c)

Phase 30D4b passed all release checks. CI measured 29.66 seconds for the initial
encoded build and 0.20 seconds for an unchanged initialization; these timings
exclude other startup work and are not Raspberry Pi measurements. Normal
Flask/Docker operation now defaults to authoritative ACV metadata. The
compatibility override ACNH_ENCODED_STORAGE=0 remains available; test fixtures
retain text by default unless explicitly opting in. Catalog refresh verifies
and writes the final authoritative payload and classification in a single
transaction rather than creating a duplicate binary copy followed by a second
conversion pass. The first-cutover safety snapshot is portable. Regression
checks compare direct publication with the previously validated conversion,
including rollback, and the existing authenticated complete restore test now
exercises encoded storage and portable JSON recovery. Container smoke checks
require the default mode to be binary, including authenticated collections,
dashboard, events and checkmarks. Source changes still hydrate JSON for
legacy installers; direct binary-native source reconciliation and removal of
remaining compatibility paths are not complete. Full runtime benchmarks and
new CI results remain pending.

## Binary-native existing-record upgrades and compaction (phase 30D5a)

Phase 30D4c passed application, container and publication checks. CI measured
11.97 seconds for initial catalog initialization and 0.17 seconds for reuse,
but direct publication left partially filled SQLite pages: primary allocation
was 26,873,856 bytes instead of the earlier 9,232,384 bytes. Cold encoded
publication now explicitly compacts the database; warm restarts still skip
publication and compaction. A fresh-container gate checks allocation below
15,000,000 bytes for the current bundled catalog (not a user DB size cap).
Existing encoded rows remain binary during base corrections, spreadsheet
reconciliation and Paradise enrichment. A shared reader/editor publishes
metadata, price and source-bound classification in the same transaction.
New catalog rows may still enter as JSON before final encoding. The final
refresh reads both representations, extends the dictionary, and retains
unchanged binary rows without hydrating the whole catalog. Compatibility mode
and portable backup export still deliberately hydrate JSON. Regression tests
cover actual spreadsheet correction of an encoded record with a zero price,
mixed rows, dictionary extension, corruption rejection and progress retention.
The new release has not yet been validated; cold compaction and true source
upgrade timings require measurement. A complete binary-only insert pipeline
and further production-code reduction remain outstanding.

## Shared binary-native insertion (phase 30D5b)

Phase 30D5a passed application, AMD64 container and ARM64/AMD64 release checks.
The primary allocation returned to 9,232,384 bytes (8.80 MiB), down from
26,873,856 bytes; all 8,601 catalog records remained intact. Cold initialization
measured 12.14 seconds and warm reuse 0.16 seconds in the CI container.
The base, spreadsheet and seven optional providers now use a shared insert
path. Encoded mode initializes a checked dictionary before the first insert,
then writes complete typed metadata and classification together. Existing
keys are insert-only; ownership and history never enter the writer. Source
JSON remains an input format, not intermediate live metadata for new records.
On fresh installs the initial dictionary may be empty; final publication
builds the full append-only dictionary and recompresses all records. Existing
binary standalone upgrades detect encoded mode automatically. Compatibility
installers still support text; older backups can be migrated without losing
custom records. Tests cover bootstrap, direct new spreadsheet entries,
duplicates, zero/null/false values, rollback and dictionary corruption.
The new CI run, cold insertion cost and Pi timings are not yet verified.

## Consolidated projection and portable-export processing (phase 30D6a)

The Phase 30D5b workflow was still running when this change was prepared.
All classification/source-stamp construction now passes through the same
projection helper, and live conversions reuse the normal projection writer.
Portable backup hydration verifies exact metadata but does not regenerate
classification and payload projections just to discard them. This preserves
the original portable JSON format and fail-closed handling of corrupt
binary records. Source audits and relationship graphs use one authoritative
metadata scan; JSON remains the independent source oracle for legacy text
rows, while encoded rows require valid bindings. Regression tests cover
portable conversion rollback, no projection writes during export, text
oracle independence and exact relationship equivalence across storage modes.
No account or history schema changes are made. Further compatibility and
performance work remains; the new release is not yet validated.

## Consolidated publication and cold-start regression correction (phase 30D6b)

Both Phase 30D5b and 30D6a passed application, AMD64 container and
ARM64/AMD64 publication checks. Phase 30D6a CI measured 9,232,384 allocated
primary database bytes and 8,601 catalog records, but cold initialization
increased to 50.05–54.72 seconds versus the 12.14-second Phase 30D5a baseline.
Warm initialization was 0.18 seconds. Newly generated encoded records now
use the codec's checked canonical round trip rather than repeating the
independent-payload audit, and compatibility/authoritative publication share
one function. Independent persisted-payload audits retain their full checks.
JSON hydration compares exact literal typed values without regenerating the
binary wire using a newer dictionary prefix; portable recovery can therefore
read valid older prefixes. The first portable safety snapshot now precedes
source installation and binary writes, rather than exporting the fully
installed catalog again. On fresh installs the snapshot may be empty of
catalog rows, but existing accounts and history are retained; existing safety
snapshots are not overwritten. Tests cover false/zero type distinctions,
canonical wire equivalence, dictionary prefix recovery, and backup ordering
and preservation after an interrupted upgrade. Actual cold-start savings and
new CI results are not yet verified. Further compatibility simplification and
whole-application performance measurement remain open.

## Nonblocking derived reference maintenance (phase 30D6c)

Phase 30D6b passed application validation, AMD64 container validation and
ARM64/AMD64 publication. CI measured cold catalog initialization at 21.72–22.36
seconds, compared with 50.05–54.72 seconds previously. Warm initialization
was 0.16 seconds, with 8,601 catalog records and 9,232,384 primary database
bytes. The reference sidecar remained 57,708,544 bytes. Sidecar preparation
now runs as a daemon maintenance thread after catalog initialization, rather
than delaying Flask availability. Bundled artwork mappings remain the safe
fallback while unavailable, stale or rebuilding; even a ready sidecar must
match the full source list before use. Startup and post-restore preparation
use generation-scoped readiness so an earlier worker cannot publish its
fingerprint after a later restore. Runtime and explicit CLI builders share
a separate filesystem lock, acquired before their read-only source snapshot;
artwork synchronization retains its own lock. No user data or reference
format changes. Tests cover nonblocking scheduling, superseded readiness,
failure fallback, and reuse of an existing sidecar. Full sidecar validation
remains part of container CI. A killed maintenance thread can leave a private
temporary file; a later startup or explicit CLI run can rebuild the derived
index. Actual first-response timing and Raspberry Pi performance are not
measured yet. Further code reduction and full benchmark work remain open.

## Database-managed projection reconciliation (phase 30D7a)

Phase 30D6c passed application and container validation and ARM64/AMD64
publication. CI retained 8,601 catalog records, 9,232,384 primary database
bytes, and 156,708 reference records in 57,708,544 sidecar bytes. Catalog
initialization measured 32.88–34.97 seconds cold and 0.21–0.22 seconds warm;
these measurements do not include full web readiness or represent Pi timings.
This cleanup removes the separate Python map of stored projections and set
of seen catalog keys. The shared projection UPSERT now uses null-safe SQLite
comparisons and reports actual changed rows. Orphaned projections are removed
with a keyed anti-join, not an independently maintained key set. Text-source
and binary-source metadata validation share one implementation, while audits
continue to use original text rather than trusting a derived copy. Alias and
seasonal journal reads reuse the shared query helper; ordinary artwork lookup
no longer repeats the optional-provider lookup. The backup and progress
formats are unchanged. Regression tests assert no-op refreshes perform no
row changes, custom null classifications are preserved, corrupt derived
classifications are repaired, and retired projections are removed without
changing user history. The new CI run and performance impact remain unverified.

## Fixed production-code reduction baseline (phase 30D7b)

Phase 30D7a passed the release workflow. Exact Git tree blob sizes establish
an immutable comparison point at commit `02c7ed8b9bcf2484d247239f6ce7133afddf69ad`.
The production scope is every Python, JS, CSS and HTML file under app/ plus
wsgi.py and docker_entrypoint.py. It includes the two shipped verification-only
modules (16,033 bytes); these are separately reported, not silently excluded.
Tests, development tools, game data, documentation and build/CI are separate.
The baseline is 567,860 bytes across 70 files, with a provisional half-size
target of 283,930 bytes. Historical exact totals using the identical scope:
Phase 29 (893f7c4) 533,869 bytes, Phase 30D4a (9e9aa9e) 559,730 bytes.
The architecture migration therefore grew the shipped source by 33,991 bytes
since Phase 29 (6.37%), despite its verified storage improvements.
Every release validation now publishes a fixed-baseline size report and a
complete sorted source inventory. The measurement uses committed Git blob
sizes, not compression, minification, or OS-dependent working-tree endings.
This baseline phase makes no runtime changes; no reduction is claimed.

Prioritize removal by actual size and inspected duplication, not by the
number of commits: web.py (65,803 bytes), style.css (39,062), app.js (30,334),
events.py (19,909), journal.py (19,043), today.js (17,828), encoded_catalog.py
(17,517), restore.py (17,514), _item_card.html (17,093), typed_codec.py (15,670).
The first three account for 135,199 bytes (23.8% of total). Candidate review:
parallel browser/server collection and dashboard behavior (preserve offline
and no-script operation), repeated catalog write/read adapters and compatibility
projections, redundant route/form dispatch and template components. Verify
call sites and behavioral equivalence before removal. Do not delete recovery,
user history, reference integrity, or source evidence merely to hit a target.
Track moved runtime code as runtime code; do not relocate it to tools or data
to improve the metric. Feasibility of the half-size goal remains unproven.

## Redundancy audit and shared form choices (phase 30D7c)

Phase 30D7b passed the release workflow. This pass inspected the largest
route, browser, template, CSS, calendar, storage and recovery components.
The new static redundancy audit scans every shipped Python, JavaScript,
HTML and CSS source, plus references in tests and developer tools. It
reports low-reference Python functions, identical function bodies and
repeated long source lines. These are review candidates, not dead-code proof:
Flask endpoints, Jinja macros, reflective lookups, CSS cascade and offline
browser/server fallback behavior must be preserved. CI publishes the report
alongside the fixed-baseline size inventory. The full static report has not
yet run in CI for this commit.

First confirmed consolidation: 13 repeated option-rendering constructs in
collection filters, preferences and event filters now use one shared Jinja
macro. Hemisphere options come from the existing query presentation schema;
selected values, legacy opening-page preference and HTML escaping are retained.
Also move the empty-event message out of the HTML title into the page body.
Regression tests cover the audit's candidate-only behavior and selected/escaped
option output. The production source delta is -908 bytes against the
567,860-byte baseline; target remains 283,930 bytes. No catalog data, binary
encoding, collection history or backup changes. Further substantial reductions
remain outstanding, especially routes, browser dispatch and card forms.

## Typed catalog installation pipeline (phase 30D7d, pass 1)

Phase 30D7c passed the release workflow, including all 381 tests and the
ARM64/AMD64 image publication. The redundancy report covered 476 Python
functions: no lexical single-reference candidates, no identical multi-statement
function-body groups, and one repeated long-line group. These conservative
results are not a proof of absence of dead code or semantic duplication.

The base catalog and all seven optional providers now pass dictionaries
rather than serializing source metadata into temporary JSON strings. The
previous binary insertion pipeline immediately parsed those strings again.
Both storage modes and both insert/update operations now share the same
row-writing implementation. Compatibility storage still serializes JSON at
the final persistence boundary; authoritative mode writes the checked typed
record and its integrity projection. Existing row identity, duplicate
insert behavior, transaction ownership and portable backup format remain
unchanged. Tests compare exact typed values in both modes, verify no source
JSON reparse on insertion, and assert atomic rollback, price handling and
unchanged history. Existing tests that consume normalized source tuples
now inspect dictionaries directly. The production delta is -337 bytes;
full CI and actual startup performance remain to be verified. This is the
first parallel-processing consolidation pass, not completion of the 50%
reduction target.

## Shared checkmark presentation and variation reads (phase 30D7d, pass 2)

The preceding typed installer commit passed AMD64 container validation;
its full application workflow was still running when this pass was prepared.
Normal cards, event rewards and variation forms now share the same hidden
checkmark-field and accessible button macros. Endpoint URLs, request fields,
CSRF, variant identifiers, event redirects and existing action labels remain
unchanged. List and detail routes share artwork/history preparation.
Variation detail and collection summaries now use the same canonical saved
state scan, retaining account/category scope, latest timestamp and stable
alias tie resolution, and ignoring retired appearances. Import validation
resolves each valid appearance once. Tests cover escaped form fields,
selection/action semantics and shared variation state scope. No persistence
or offline queue format changes. Production delta: -283 bytes; cumulative
source size 566332 bytes. New CI is not yet verified. Remaining
large-scale consolidation and the feasibility of the half-size goal are open.


## Shared account catalog scan (phase 30D7d, pass 3)

Pass 2 completed 384 application tests with one error: the typed installer
fixture requested the full catalog join before its projection tables existed.
AMD64 container validation passed; publication was skipped. Use the existing
CatalogReader projection availability for the collection query, rather than
joining a table unconditionally. Text rows retain JSON fallback; unreadable
authoritative binary rows still fail closed. The collection list, detail,
search, dashboard, seasonal catalog rewards and recipe milestones share the
account-scoped catalog query. Seasonal catalog rewards now obtain ownership,
history and artwork from the same scan instead of per-item SQL queries.
Preserve the existing routes, category order, account scope and independent
variation history. The new regression covers absent/corrupt projections,
account isolation, artwork and history, and binary fail-closed behavior.
Production source delta: -170 bytes; cumulative source size 566162 bytes.
Full application and container validation remain pending for this commit.


## Account query regression repair (phase 30D7d, stabilization)

Pass 3 failed 107 of 385 application tests and the authenticated container
smoke check. The new query bound one extra account parameter; two journal
fixtures also do not have position or artwork-path columns. The ownership
and history joins now explicitly reuse SQLite parameter ?1, with the remaining
parameters bound once in SQL order. Journal scans request only the artwork
presence field and use name ordering. No user data or schema migration changes.
A local isolated SQLite harness exercised 78 query cases using the corrected
query and simulated projection fragments, including account isolation and
minimal schemas. This is not a full application run. Add a targeted regression
for minimal journal scans and a fast CI gate before the existing full validation
and Docker build; all release checks remain required. Production source delta:
64 bytes; cumulative source size 566226 bytes. Further refactoring is paused
until CI confirms the repair.


## Restore classification-only query budget (phase 30D7d, stabilization)

The previous repair passed the fast CI gate and AMD64 container validation.
The full application suite passed 385 of 386 tests; its sole failure was the
existing single-query collection assertion (four traced statements instead
of one). Classification-only reads need the compact classification and its
source stamp, not the separate full-record dictionary. Restore the original
one-statement join for this path; fall back to null classification only when
the projection table or classification columns are absent. Other SQL errors
propagate, and full-record reads still use the checked dictionary reader.
The original query-budget test is unchanged. A new independent fixture
checks one-statement indexed list/detail reads, source binding and fallback
on missing or older schemas, and runs in the fast CI gate. An isolated local
SQLite harness exercised 24 classification list/detail cases across four
schema states, plus a plain query and unrelated SQL error propagation. The
full repository suite was not run locally. Production source delta: 603
bytes; cumulative source size 566829 bytes. Further simplification remains
paused pending successful release validation.
