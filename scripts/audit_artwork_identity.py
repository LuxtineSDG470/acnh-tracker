"""Read-only artwork identity triage. Hash equality is not visual verification."""
import argparse
import io
import json
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.artwork_archives import local_manifest, original_id, check_zip, image_bytes
from scripts.artwork_review import review_groups, authenticity_pairs
from scripts.artwork_authenticity_review import review_authenticity_pairs


def audit_identity(base, art, release):
    assets={}
    by_hash=defaultdict(list)
    references=defaultdict(list)
    for filename,archive in release['archives'].items():
        for asset,row in archive['assets'].items():
            if asset in assets:
                raise ValueError('Duplicate release asset: '+asset)
            assets[asset]=dict(row,archive=filename)
            by_hash[row['sha256']].append(asset)

    def add(asset,category,name,style,variant=None):
        if asset not in assets:
            raise ValueError(f'Unknown asset {asset} for {category}/{name}')
        references[asset].append(dict(category=category,name=name,style=style,variant=variant))

    for category,names in art['items'].items():
        for name,entries in names.items():
            for entry in entries:
                add(entry['asset'],category,name,entry['style'],entry.get('variant'))
    for category,name,path in base['image_mappings']:
        add(original_id(path),category,name,'original')

    def keys(rows):
        return {(r['category'],r['name']) for r in rows}

    def describe(asset):
        return dict(asset=asset,path=assets[asset]['path'],legacy=assets[asset].get('legacy'),
                    source_url=art['urls'].get(asset),references=references.get(asset,[]))

    shared=[describe(a) for a,r in sorted(references.items()) if len(keys(r))>1]
    cross=[]
    variant_collisions=[]
    genuine_collisions=[]
    duplicates=[(h,sorted(ids)) for h,ids in sorted(by_hash.items()) if len(ids)>1]
    # Include even a single asset reused for multiple labels or authenticity types.
    for h,ids in sorted(by_hash.items()):
        rows=[r for a in ids for r in references.get(a,[])]
        if len(keys(rows))>1:
            fallback=all(r['category']=='miles' and r['style']=='original' for r in rows)
            fallback=fallback and all(assets[a].get('legacy','').endswith('-game_icon_fallback.png')
                                      for a in ids if references.get(a))
            cross.append(dict(sha256=h,reason='hidden_miles_fallback' if fallback else 'review_required',
                              assets=[describe(a) for a in sorted(ids)]))
        labels=defaultdict(set)
        authenticity=defaultdict(set)
        for row in rows:
            k=(row['category'],row['name'],row['style'])
            if row['variant']:
                labels[k].add(row['variant'])
            if row['category']=='art' and row['style']!='original':
                fake=row['style'].startswith('counterfeit_')
                style=row['style'].removeprefix('counterfeit_')
                authenticity[(row['name'],style)].add(fake)
        for (cat,name,style),values in sorted(labels.items()):
            if len(values)>1:
                variant_collisions.append(dict(category=cat,name=name,style=style,labels=sorted(values),
                                               sha256=h,assets=[describe(a) for a in sorted(ids)]))
        for (name,style),values in sorted(authenticity.items()):
            if values=={True,False}:
                genuine_collisions.append(dict(name=name,style=style,sha256=h,
                                               assets=[describe(a) for a in sorted(ids)]))
    unassigned=sorted(set(assets)-set(references))
    report = dict(release_version=release['version'],total_assets=len(assets),
                spreadsheet_assets=sum('legacy' not in r for r in assets.values()),
                original_assets=sum('legacy' in r for r in assets.values()),
                assigned_assets=len(references),unassigned_spreadsheet=sum('legacy' not in assets[a] for a in unassigned),
                unassigned_original=sum('legacy' in assets[a] for a in unassigned),
                unassigned_assets=[describe(a) for a in unassigned],
                duplicate_hash_groups=len(duplicates),duplicate_hash_assets=sum(len(ids) for _,ids in duplicates),
                shared_asset_ids=shared,cross_collectible_duplicates=cross,
                variation_collisions=variant_collisions,authenticity_collisions=genuine_collisions,
                authenticity_pairs=authenticity_pairs(art, assets),
                visual_verification_complete=False)
    return review_authenticity_pairs(review_groups(report))


def audit_bundle(bundle):
    base=json.loads((bundle/'catalog.json').read_bytes())
    art=json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    return audit_identity(base,art,local_manifest(bundle))


def previews(bundle, report, output):
    """Generate review pages for flagged groups from checksum-verified local ZIPs."""
    from PIL import Image, ImageDraw
    from contextlib import ExitStack
    release=local_manifest(bundle)
    if report['release_version']!=release['version']:
        raise ValueError('Report and local release versions differ')
    lookup={a:(filename,row) for filename,desc in release['archives'].items()
            for a,row in desc['assets'].items()}
    output.mkdir(parents=True,exist_ok=True)
    groups=report['cross_collectible_duplicates']+report['variation_collisions']+report['authenticity_collisions']
    # Each group contains the same hash; a representative is enough for the
    # image, but every source identity stays in the report and caption.
    from textwrap import wrap
    with ExitStack() as stack:
        zips={}
        def read_image(asset):
            filename,row=lookup[asset]
            if filename not in zips:
                path=bundle/'artwork-groups'/filename
                check_zip(path,release['archives'][filename])
                zips[filename]=stack.enter_context(ZipFile(path))
            with Image.open(io.BytesIO(image_bytes(zips[filename],row))) as source:
                if source.width*source.height > 16_000_000:
                    raise ValueError('Artwork image dimensions too large')
                return source.convert('RGBA')

        for i,group in enumerate(groups,1):
            rows=group['assets']
            asset=rows[0]['asset']
            thumbnail=read_image(asset)
            thumbnail.thumbnail((400,400))
            labels=sorted({r['category']+'/'+r['name']+' / '+r['style']+
                           (' / '+r['variant'] if r['variant'] else '')
                           for a in rows for r in a['references']})
            lines=[line for label in labels for line in wrap(label,width=88)]
            page=Image.new('RGB',(680,460+18*len(lines)),'#eeeeee')
            draw=ImageDraw.Draw(page)
            draw.text((12,8),f'Review group {i}: {group["sha256"][:16]}',fill='black')
            page.paste(thumbnail,((680-thumbnail.width)//2,35),thumbnail)
            for j,line in enumerate(lines):
                draw.text((12,445+18*j),line,fill='black')
            page.save(output/f'group-{i:03}.png')

        # Include all genuine/counterfeit pairs, even when the byte hashes differ.
        from PIL import ImageChops
        from scripts.artwork_focus import write_focused_pair
        comparisons = []
        for i,pair in enumerate(report['authenticity_pairs'],1):
            sides = [('Genuine', pair['genuine']), ('Counterfeit', pair['counterfeit'])]
            for gi,g in enumerate(pair['genuine'],1):
                for fi,f in enumerate(pair['counterfeit'],1):
                    left, right = read_image(g['asset']), read_image(f['asset'])
                    same_pixels = left.size == right.size and left.tobytes() == right.tobytes()
                    if pair['visual_review']['status'] != 'confirmed':
                        write_focused_pair(output/'focused',f'authenticity-{i:03}-{gi}-{fi}',left,right)
                    # Difference on a common white background is only a triage metric.
                    def normalized(im):
                        bg = Image.new('RGBA', im.size, 'white')
                        bg.alpha_composite(im)
                        return bg.convert('RGB').resize((128,128))
                    diff = ImageChops.difference(normalized(left), normalized(right))
                    histogram = diff.histogram()
                    mean_difference = round(sum((j%256)*n for j,n in enumerate(histogram))/(128*128*3*255),6)
                    comparisons.append(dict(name=pair['name'],style=pair['style'],
                                            genuine=g['asset'],counterfeit=f['asset'],
                                            identical_decoded_pixels=same_pixels,
                                            genuine_dimensions=list(left.size),counterfeit_dimensions=list(right.size),
                                            normalized_mean_difference=mean_difference))
            page = Image.new('RGB',(860,80+420*max(1,len(pair['genuine']),len(pair['counterfeit']))),'#eeeeee')
            draw = ImageDraw.Draw(page)
            draw.text((12,8),pair['name']+' / '+pair['style'],fill='black')
            draw.text((12,20), 'Review: '+pair['visual_review']['status'], fill='black')
            for column,(label,entries) in enumerate(sides):
                x = 20+column*420
                draw.text((x,32),label,fill='black')
                if not entries:
                    draw.text((x,70),'No source reference',fill='black')
                for j,entry in enumerate(entries):
                    image=read_image(entry['asset'])
                    image.thumbnail((400,380))
                    y=60+j*420
                    page.paste(image,(x+(400-image.width)//2,y),image)
                    draw.text((x,y+386),entry['asset'][:20],fill='black')
            page.save(output/f'authenticity-{i:03}.png')
        (output/'authenticity-pixel-comparison.json').write_text(
            json.dumps(comparisons,indent=2)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=ROOT/'bundle')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--previews',type=Path)
    args=parser.parse_args()
    report=audit_bundle(args.bundle)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if args.previews:
        previews(args.bundle,report,args.previews)
    print(f"{report['total_assets']} release assets; {len(report['cross_collectible_duplicates'])} cross-key duplicate groups; "
          f"{len(report['variation_collisions'])} variation collision groups; "
          f"{len(report['authenticity_collisions'])} authenticity collision groups. Visual review: {report['authenticity_visual_review_summary']}.")


if __name__=='__main__':
    main()
