"""Typed artwork references, separate from content hashes and entity identity.

Preserve all release assets and exact mappings, including unmapped assets,
optional collection artwork and historical variation anchors. This does not
change artwork files, selection order or existing review decisions.
"""
from collections import Counter
import hashlib

from . import typed_codec as codec
from .artwork_archives import original_id
from .entity_relationships import collectible, variation


def asset_records(release, art):
    """Yield a complete asset inventory without deduplicating identical bytes."""
    seen=set()
    spreadsheet=set()
    for archive,desc in sorted(release['archives'].items()):
        for asset,row in sorted(desc['assets'].items()):
            ref=codec.AssetRef(asset)
            if asset in seen:
                raise ValueError('Duplicate artwork asset: '+asset)
            seen.add(asset)
            if 'legacy' in row:
                if original_id(row['legacy'])!=asset:
                    raise ValueError('Original artwork ID mismatch: '+asset)
                url=None
            else:
                spreadsheet.add(asset)
                url=art['urls'].get(asset)
                if not isinstance(url,str) or hashlib.sha256(url.encode()).hexdigest()!=asset:
                    raise ValueError('Spreadsheet artwork URL ID mismatch: '+asset)
            yield dict(asset=ref,archive=archive,metadata=dict(row),
                       content_sha256=bytes.fromhex(row['sha256']),source_url=url)
    if spreadsheet!=set(art['urls']):
        raise ValueError('Artwork URL inventory differs from release')


def mapping_records(base,art,optional,registry,assets,keys):
    """Preserve original entry order, exact labels, styles and all extra fields."""
    anchors={}
    for category,items in registry.items():
        for name,rows in items.items():
            for sources,anchor,label,aliases in rows:
                if label is not None:
                    key=(category,name,label)
                    if key in anchors:
                        raise ValueError('Duplicate active variation artwork label')
                    anchors[key]=variation(category,name,anchor)
    linked=set()

    def record(category,name,entry,origin,position):
        if (category,name) not in keys:
            raise ValueError('Unknown artwork collectible: '+category+'/'+name)
        asset=entry['asset']
        if asset not in assets:
            raise ValueError('Unknown mapped artwork asset: '+asset)
        label=entry.get('variant')
        ref=anchors.get((category,name,label))
        if ref is not None:
            linked.add((category,name,label))
        # Asset is encoded exactly once in the mapping; all remaining fields
        # are retained without an allowlist, including style and variant.
        fields={key:value for key,value in entry.items() if key!='asset'}
        return dict(entity=collectible(category,name),asset=codec.AssetRef(asset),
                    variation=ref,origin=origin,position=position,fields=fields)

    for position,(category,name,path) in enumerate(base['image_mappings']):
        yield record(category,name,dict(asset=original_id(path),style='original',legacy=path),
                     'original',position)
    for category,items in art['items'].items():
        for name,entries in items.items():
            for position,entry in enumerate(entries):
                yield record(category,name,entry,'spreadsheet',position)
    for category,items in optional.items():
        for name,row in items.items():
            for position,entry in enumerate(row['artwork']):
                yield record(category,name,entry,'optional',position)
    if linked!=set(anchors):
        raise ValueError('Active variation artwork coverage differs: '+str(len(set(anchors)-linked)))


def audit_artwork(base,art,release,optional,registry,keys):
    """Round-trip all distinct assets and all mapping occurrences."""
    assets={}
    mapped=set()
    counts=Counter()
    styles=Counter()
    variants=set()
    digest=hashlib.sha256()
    wire_bytes=0

    def check(value):
        nonlocal wire_bytes
        raw=codec.checked_payload(value)
        wire_bytes+=len(raw)
        digest.update(len(raw).to_bytes(4,'big'))
        digest.update(raw)

    for record in asset_records(release,art):
        key=record['asset'].key
        assets[key]=record['content_sha256']
        counts['original_assets' if 'legacy' in record['metadata'] else 'spreadsheet_assets']+=1
        check(record)
    for record in mapping_records(base,art,optional,registry,assets,keys):
        mapped.add(record['asset'].key)
        counts[record['origin']+'_mappings']+=1
        styles[record['fields']['style']]+=1
        if record['variation'] is not None:
            variants.add(record['variation'])
            counts['variation_mappings']+=1
        check(record)
    return dict(assets=len(assets),mapped_assets=len(mapped),
                unmapped_assets=len(assets)-len(mapped),
                distinct_content_hashes=len(set(assets.values())),
                active_variations=len(variants),counts=dict(counts),
                styles=dict(styles),wire_bytes=wire_bytes,sha256=digest.hexdigest(),
                visual_verification_complete=False,persistent_storage=False)
