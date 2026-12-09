"""Read-only decoded-pixel and perceptual artwork audit.

No similarity score proves identity. No catalog, artwork or user data is changed.
Run in CI with hydrated, verified release archives, never in the tracker.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import io
import json
from pathlib import Path
from zipfile import ZipFile

from app.artwork_archives import local_manifest, original_id, check_zip, image_bytes
from scripts.compare_artwork_icons import pixel_digest

ROOT = Path(__file__).resolve().parents[1]
HAMMING_LIMIT = 4
BAND_WIDTHS = (13, 13, 13, 13, 12)
COLOR_LIMIT = 0.035
ASPECT_LIMIT = 0.10
DEFAULT_BUDGET = 2_000_000


@dataclass
class Fingerprint:
    pixels: str
    dhash: int
    size: tuple
    thumb: object
    alpha: object


def fingerprint(image):
    from PIL import Image
    rgba = image.convert('RGBA')
    background = Image.new('RGBA', rgba.size, '#eeeeee')
    background.alpha_composite(rgba)
    rgb = background.convert('RGB')
    small = rgb.convert('L').resize((9, 8), Image.Resampling.LANCZOS)
    values = list(small.getdata())
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (values[y*9+x] > values[y*9+x+1])
    return Fingerprint(pixel_digest(rgba), bits, rgba.size,
                       rgb.resize((32, 32), Image.Resampling.LANCZOS),
                       rgba.getchannel('A').resize((32,32), Image.Resampling.LANCZOS))


def bands(value):
    # At distance <=4, at least one of the five disjoint bands matches.
    offset = 0
    for i, width in enumerate(BAND_WIDTHS):
        yield i, (value >> offset) & ((1 << width)-1)
        offset += width


def color_difference(left, right):
    from PIL import ImageChops, ImageStat
    return sum(ImageStat.Stat(ImageChops.difference(left, right)).mean)/(3*255)


def foreground_difference(left, right):
    """Compare on the union of visible silhouettes; transparent padding is not evidence."""
    from PIL import ImageChops, ImageStat
    union = ImageChops.lighter(left.alpha, right.alpha).point(lambda p: 255 if p >= 16 else 0)
    count = union.histogram()[255]
    if not count:
        return None, 0.0
    difference = ImageChops.difference(left.thumb, right.thumb)
    return sum(ImageStat.Stat(difference, mask=union).mean)/(3*255), count/(32*32)


def review_context(left, right, kind):
    """Context for sorting only, not an assertion of equivalent or correct artwork."""
    shared = scopes(left) & scopes(right)
    if kind == 'variation':
        return 'labeled_variations'
    if shared and all(cat in ('fish','bugs','deepsea') and style == 'furniture'
                      for cat,style in shared):
        return 'critter_container'
    if shared == {('miles','original')}:
        return 'achievement_postcard'
    return 'cross_collectible_other'


def preview_selection(candidates, limit):
    """Round-robin across contexts and categories, without dropping JSON evidence."""
    if limit <= 0:
        return []
    buckets = defaultdict(list)
    for row in candidates:
        buckets[(row['context'], tuple(tuple(scope) for scope in row['scopes']))].append(row)
    # Cross-item discrepancies outside obvious shared-design contexts first.
    priority = {'cross_collectible_other':0,'labeled_variations':1,
                'critter_container':2,'achievement_postcard':3}
    order = sorted(buckets, key=lambda key:(priority.get(key[0],4),key[1]))
    chosen = []
    for rank in range(max((len(v) for v in buckets.values()),default=0)):
        for key in order:
            if rank < len(buckets[key]):
                chosen.append(buckets[key][rank])
                if len(chosen) >= limit:
                    return chosen
    return chosen


def aspect_difference(a, b):
    return abs(a[0]*b[1]-b[0]*a[1])/max(a[0]*b[1],b[0]*a[1])


def references(base, art):
    """Keep all source mappings, including original art; never infer identities."""
    result = defaultdict(set)
    for category,names in art['items'].items():
        for name,entries in names.items():
            for entry in entries:
                result[entry['asset']].add((category,name,entry['style'],entry.get('variant') or ''))
    for category,name,path in base['image_mappings']:
        result[original_id(path)].add((category,name,'original',''))
    return result


def scopes(refs):
    return {(r[0],r[2]) for r in refs}


def relation(a, b):
    """Prioritize different base items, then distinct variation labels."""
    if any((x[0],x[1]) != (y[0],y[1]) for x in a for y in b
           if (x[0],x[2]) == (y[0],y[2])):
        return 'cross_collectible'
    if any(x[:3] == y[:3] and x[3] != y[3] and x[3] and y[3]
           for x in a for y in b):
        return 'variation'
    return None


def scan(fingerprints, mappings, budget=DEFAULT_BUDGET):
    """Exhaustively index exact pixels; band-index near pairs in matching scopes.

    The comparison budget limits expensive candidate comparisons, not indexing.
    Hitting it is reported explicitly as incomplete near-pair coverage.
    """
    if budget < 1:
        raise ValueError('Comparison budget must be positive')
    exact = defaultdict(list)
    for key,fp in sorted(fingerprints.items()):
        exact[fp.pixels].append(key)
    exact_groups = [dict(pixel_sha256=p,byte_sha256=keys)
                    for p,keys in sorted(exact.items()) if len(keys)>1]
    index = defaultdict(list)
    candidates = []
    comparisons = 0
    near_complete = True
    indexed = 0
    for key,fp in sorted(fingerprints.items()):
        tokens = [(scope,i,value) for scope in sorted(scopes(mappings[key]))
                  for i,value in bands(fp.dhash)]
        previous = set()
        for token in tokens:
            previous.update(index[token])
        for other in sorted(previous):
            old = fingerprints[other]
            distance = (fp.dhash ^ old.dhash).bit_count()
            if distance > HAMMING_LIMIT or fp.pixels == old.pixels:
                continue
            kind = relation(mappings[key],mappings[other])
            if kind is None or aspect_difference(fp.size,old.size)>ASPECT_LIMIT:
                continue
            if comparisons >= budget:
                near_complete = False
                break
            comparisons += 1
            difference = color_difference(fp.thumb,old.thumb)
            if difference <= COLOR_LIMIT:
                foreground, coverage = foreground_difference(fp,old)
                candidates.append(dict(left=other,right=key,relation=kind,
                    context=review_context(mappings[key],mappings[other],kind),
                    scopes=sorted(scopes(mappings[key]) & scopes(mappings[other])),
                    hamming_distance=distance,mean_color_difference=round(difference,6),
                    foreground_mean_difference=round(foreground,6) if foreground is not None else None,
                    foreground_coverage=round(coverage,6)))
        if not near_complete:
            break
        for token in tokens:
            index[token].append(key)
        indexed += 1
    candidates.sort(key=lambda c:(c['relation']!='cross_collectible',
                                 c['foreground_mean_difference'] is None,
                                 c['foreground_mean_difference'] if c['foreground_mean_difference'] is not None else 1,
                                 c['mean_color_difference'],c['hamming_distance'],c['left'],c['right']))
    return dict(exact_pixel_groups=exact_groups,near_candidates=candidates,
                near_comparisons=comparisons,near_comparison_budget=budget,
                near_indexed_unique_files=indexed,near_scan_complete=near_complete,
                exact_pixel_scan_complete=True,
                overall_visual_verification_complete=False)


def audit(bundle, budget=DEFAULT_BUDGET):
    from PIL import Image
    release = local_manifest(bundle)
    base = json.loads((bundle/'catalog.json').read_bytes())
    art = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    refs = references(base,art)
    by_hash = defaultdict(list)
    mappings = defaultdict(set)
    fingerprints = {}
    found = set()
    for filename,archive in sorted(release['archives'].items()):
        members = [(asset,row) for asset,row in sorted(archive['assets'].items()) if asset in refs]
        if not members:
            continue
        path = bundle/'artwork-groups'/filename
        check_zip(path,archive)
        with ZipFile(path) as z:
            for asset,row in members:
                found.add(asset)
                digest = row['sha256']
                by_hash[digest].append(dict(asset=asset,archive=filename,path=row['path'],
                    source_url=art['urls'].get(asset),legacy=row.get('legacy'),
                    references=sorted(refs[asset])))
                mappings[digest].update(refs[asset])
                if digest in fingerprints:
                    continue
                with Image.open(io.BytesIO(image_bytes(z,row))) as image:
                    if image.width*image.height>16_000_000:
                        raise ValueError('Artwork dimensions exceed audit safety limit')
                    fingerprints[digest] = fingerprint(image)
    if found != set(refs):
        raise ValueError('Assigned artwork missing from release manifest')
    result = scan(fingerprints,mappings,budget)
    flagged = {key for group in result['exact_pixel_groups'] for key in group['byte_sha256']}
    flagged.update(key for row in result['near_candidates'] for key in (row['left'],row['right']))
    result.update(schema=2,release_version=release['version'],assigned_assets=len(found),
        release_assets=sum(len(a['assets']) for a in release['archives'].values()),
        unique_assigned_byte_hashes=len(fingerprints),
        unassigned_assets_excluded=sum(len(a['assets']) for a in release['archives'].values())-len(found),
        near_scope='same category and image style; distinct collectible or variation labels',
        exact_scope='all assigned assets, distinct byte hashes, all categories/styles',
        thresholds=dict(hamming=HAMMING_LIMIT,mean_color_difference=COLOR_LIMIT,aspect=ASPECT_LIMIT),
        near_counts=dict(Counter(c['relation'] for c in result['near_candidates'])),
        context_counts=dict(Counter(c['context'] for c in result['near_candidates'])),
        flagged_files={key:dict(dimensions=list(fingerprints[key].size),assets=by_hash[key])
                       for key in sorted(flagged)})
    return result,fingerprints


def preview(result, bundle, output, limit=60):
    """Read native pixels for selected pairs; record exactly which pairs appear."""
    from PIL import Image, ImageDraw
    from textwrap import wrap
    output.mkdir(parents=True,exist_ok=True)
    release = local_manifest(bundle)
    if release['version'] != result['release_version']:
        raise ValueError('Preview release changed')
    rows=[]
    for group in result['exact_pixel_groups']:
        keys=group['byte_sha256']
        rows.append((keys[0],keys[1],'Exact decoded pixels (different file bytes)','exact_pixels'))
    rows=rows[:limit]
    for c in preview_selection(result['near_candidates'], max(0,limit-len(rows))):
        rows.append((c['left'],c['right'],
                     f"{c['relation']} | dHash {c['hamming_distance']} | foreground {c['foreground_mean_difference']}",
                     c['context']))
    records=[]
    with ExitStack() as stack:
        zips={}
        for i,(left,right,caption,context) in enumerate(rows,1):
            page=Image.new('RGB',(780,470),'white')
            draw=ImageDraw.Draw(page)
            draw.text((10,8),caption,fill='black')
            for x,key in ((10,left),(400,right)):
                asset=result['flagged_files'][key]['assets'][0]
                archive=asset['archive']
                desc=release['archives'][archive]
                if archive not in zips:
                    path=bundle/'artwork-groups'/archive
                    check_zip(path,desc)
                    zips[archive]=stack.enter_context(ZipFile(path))
                row=desc['assets'][asset['asset']]
                if row['sha256'] != key:
                    raise ValueError('Preview asset checksum changed')
                with Image.open(io.BytesIO(image_bytes(zips[archive],row))) as source:
                    rgba=source.convert('RGBA')
                # Crop transparent margins only for inspection; never modify the source.
                bounds=rgba.getchannel('A').getbbox()
                crop=rgba.crop(bounds) if bounds else rgba
                original_size=crop.size
                scale=min(320/crop.width,280/crop.height)
                crop=crop.resize((max(1,int(crop.width*scale)),max(1,int(crop.height*scale))),
                                 Image.Resampling.NEAREST if scale>1 else Image.Resampling.LANCZOS)
                bg=Image.new('RGBA',crop.size,'#eeeeee')
                bg.alpha_composite(crop)
                page.paste(bg.convert('RGB'),(x+(360-crop.width)//2,32))
                draw.text((x,319),key[:20]+' / '+str(original_size),fill='black')
                refs=sorted({tuple(r) for a in result['flagged_files'][key]['assets'] for r in a['references']})
                lines=[line for r in refs for line in wrap(' / '.join(r),52)]
                draw.multiline_text((x,339),'\n'.join(lines[:8]),fill='black')
            filename=f'similarity-{i:04}.png'
            page.save(output/filename)
            records.append(dict(file=filename,left=left,right=right,context=context))
    result['preview_pairs']=records
    return len(records)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=ROOT/'bundle')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--previews',type=Path)
    parser.add_argument('--budget',type=int,default=DEFAULT_BUDGET)
    args=parser.parse_args()
    result,fingerprints=audit(args.bundle,args.budget)
    if args.previews:
        result['preview_count']=preview(result,args.bundle,args.previews)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"Artwork similarity: {result['assigned_assets']} assigned assets, "
          f"{result['unique_assigned_byte_hashes']} distinct files; "
          f"{len(result['exact_pixel_groups'])} exact decoded-pixel groups, "
          f"{len(result['near_candidates'])} near candidates; "
          f"near scan complete={result['near_scan_complete']}. Manual review required.")


if __name__=='__main__':
    main()
