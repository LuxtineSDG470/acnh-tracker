"""Read-only verification of a freshly seeded CI installation.

Compare exact catalog keys, not merely counts. Existing customized user
installations may legitimately contain additional records or artwork mappings.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from . import spreadsheet, optional_collections, paradise
from .entity_codec import audit_rows
from .typed_codec import checked_payload, build_dictionary
from .entity_relationships import audit_graph
from . import variation_identity
from .entity_index import verify_index, source_matches
from .display import availability_mask, display_metadata, indexed_critter_fields, indexed_display_fields, indexed_subtype
from .dashboard import critter_entry
from .entity_schema import CRITTERS
from .artwork_archives import original_id
from .artwork_sync import active_path
from .seed import BUNDLE_DIR, inspect_bundled_data


def expected_catalog(bundle=BUNDLE_DIR):
    records,mappings,_=inspect_bundled_data(bundle)
    baseline={(r[0],r[1]) for r in records}
    manifest=json.loads((bundle/'catalog.json').read_bytes())
    retired=set(manifest.get('retired_diy_recipes',[])) & {'Spooky flooring','Spooky rug','Spooky wall'}
    baseline-={('diy',name) for name in retired}
    overlay=json.loads((bundle/'spreadsheet-catalog.json').read_bytes())
    baseline.update((r['category'],r['name']) for r in overlay['records'] if 'position' in r)
    art=json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    optional=optional_collections.build(overlay,art,bundle)
    keys=baseline | {(category,key) for category,rows in optional.items() for key in rows}
    return keys,set(mappings),optional


def verify_keys(expected,actual,label):
    missing=expected-actual
    extra=actual-expected
    if missing or extra:
        raise ValueError(f'{label}: expected {len(expected)}, actual {len(actual)}; '
                         f'missing {len(missing)} {sorted(missing)[:5]}; '
                         f'unexpected {len(extra)} {sorted(extra)[:5]}')


def verify_installation(root,bundle=BUNDLE_DIR):
    keys,mappings,optional=expected_catalog(bundle)
    with closing(sqlite3.connect(root/'tracker.sqlite3')) as db:
        verify_keys(keys,set(db.execute('SELECT category,name FROM catalog_items')),'Catalog identities')
        verify_keys(mappings,set(db.execute('SELECT category,name,path FROM catalog_images')),'Artwork mappings')
        classification=audit_rows((cat,name,json.loads(raw)) for cat,name,raw in
                                  db.execute('SELECT category,name,metadata FROM catalog_items'))
        index=verify_index(db)
        if index['rows']!=len(keys) or index['payload_bytes']!=classification['compact_payload_bytes']:
            raise ValueError('Incomplete compact entity index coverage')
        print(f"Persistent entity index: {index['rows']} rows, {index['payload_bytes']} binary payload bytes",flush=True)
        print(f"Index source integrity stamps: {index['stamp_bytes']} bytes",flush=True)
        def catalog_values():
            for category,name,position,price,raw in db.execute('SELECT category,name,position,price,metadata FROM catalog_items'):
                yield dict(category=category,name=name,position=position,price=price,metadata=json.loads(raw))
        dictionary=build_dictionary(catalog_values())
        manifest_bytes=len(checked_payload(dictionary.manifest()))
        typed_rows=typed_bytes=dictionary_bytes=0
        for value in catalog_values():
            typed_bytes+=len(checked_payload(value))
            dictionary_bytes+=len(checked_payload(value,dictionary))
            typed_rows+=1
        if typed_rows!=len(keys):
            raise ValueError('Incomplete typed catalog coverage')
        print(f'Full typed catalog values: {typed_rows} rows, {typed_bytes} wire bytes verified (not stored)',flush=True)
        print(f'Catalog dictionary: {len(dictionary.fields)} field IDs, {len(dictionary.strings)} string IDs; {dictionary_bytes} record bytes + {manifest_bytes} manifest bytes (not database size)',flush=True)
        relationships=audit_graph(db,variation_identity.load(bundle))
        print(f"Typed entity relationships: {relationships['edges']} edges; {relationships['relations']}; unresolved={relationships['unresolved']}; ambiguous={relationships['ambiguous']}",flush=True)
        checked=physical=subtypes=other_fields=0
        for category,raw,payload,stamp in db.execute('''SELECT c.category,c.metadata,e.payload,e.source_stamp FROM catalog_items c
                JOIN catalog_entity_index e ON e.category=c.category AND e.name=c.name'''):
            if not source_matches(raw,payload,stamp):
                raise ValueError('Encoded source stamp differs: '+category)
            meta=json.loads(raw)
            if display_metadata(category,meta,payload=payload)!=display_metadata(category,meta):
                raise ValueError('Encoded display metadata differs: '+category)
            subtypes+=indexed_subtype(category,meta,payload) is not None
            if category not in CRITTERS:
                other_fields+=len(indexed_display_fields(category,meta,payload))
                continue
            physical+=len(indexed_critter_fields(category,meta,payload))
            for hemi in ('north','south'):
                if critter_entry(category,'audit',meta,hemi,payload=payload,verified=True)!=critter_entry(category,'audit',meta,hemi):
                    raise ValueError('Encoded creature dashboard projection differs')
                if availability_mask(meta,hemi,payload=payload,category=category,verified=True)!=availability_mask(meta,hemi):
                    raise ValueError('Encoded seasonal availability differs')
                checked+=1
        print(f'Encoded seasonal availability: {checked} hemisphere projections verified',flush=True)
        print(f'Encoded creature attributes: {physical} lossless field projections verified',flush=True)
        print(f'Encoded catalog presentation: {subtypes} exact subtypes, {other_fields} other fields verified',flush=True)
        if classification['rows']!=len(keys):
            raise ValueError('Incomplete entity classification coverage')
        print(f"Entity schema v{classification['version']}: {classification['rows']} catalog round-trips across {len(classification['categories'])} categories",flush=True)
        for category,rows in optional.items():
            for key,raw in db.execute('SELECT name,metadata FROM catalog_items WHERE category=?',(category,)):
                meta=json.loads(raw)
                if meta.get('display_name')!=rows[key]['name']:
                    raise ValueError(f'Incorrect optional display name: {category}/{key}')
                if category=='paradise' and any(meta.get(k)!=v for k,v in paradise.detail_metadata(rows[key]).items()):
                    raise ValueError(f'Incorrect Paradise request details: {key}')
    for _,_,path in mappings:
        if not (active_path(root,original_id(path)) or (root/'artwork'/path).is_file()):
            raise ValueError('Mapped artwork missing: '+path)
    for category,rows in optional.items():
        for key,row in rows.items():
            for entry in row['artwork']:
                if not spreadsheet.asset_path(root,entry['asset']):
                    raise ValueError(f'Optional artwork missing: {category}/{key}/{entry["style"]}')
    return dict(Counter(category for category,_ in keys))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=Path('/data'))
    args=parser.parse_args()
    counts=verify_installation(args.data_dir)
    print(f'Verified {sum(counts.values())} exact catalog identities, original mappings and optional artwork: {counts}',flush=True)
