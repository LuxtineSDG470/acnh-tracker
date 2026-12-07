#!/usr/bin/env python3
"""Prepare Nook Miles stamp art; network/browser dependencies are maintenance-only."""
import argparse
import base64
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.seed import IMAGE_PACK, inspect_bundled_data
from scripts.expand_diy import key, get_artwork

AC_MILES = 'https://acmiles.com/'
# Nookipedia's permanent achievement table explicitly associates these game
# illustrations with the listed achievements. They are NOT completed stamps.
ICON_GROUPS = {
    '3/31/Sea_Creatures': ['Deep Dive', 'Underwater Understudy'],
    '2/29/Cooking': ['Writing a Cookbook?', 'Mmm-Mmm-Miles!'],
    'b/bd/Tools': ['Nice to Meet You, Gyroid!', 'Gyroid Getter'],
    '9/92/Produce': ['Sprout Out Loud', 'Executive Producer'],
    'b/b3/Communication': ['You Otter Know', 'Set Sail for Adventure', 'Come Home to the Roost', 'Stretch to Refresh!'],
    '1/13/Hotel': ['Decorate a Hotel Room', 'Take Tourists to the Hotel', 'DIY Goods Wanted!'],
}
ICONS = {name: f'https://dodo.ac/np/images/{stem}_NH_Nook_Miles_Icon.png'
         for stem, names in ICON_GROUPS.items() for name in names}


def stamp_key(name):
    # Exact names, with punctuation and case normalization only. No fuzzy matching.
    return re.sub(r'[^\w]', '', key(name))


def index_stamps(images):
    """Select the final stamp in source DOM order for each named achievement."""
    result = {}
    for image in images:
        alt = image.get('alt', '').strip()
        if not alt.casefold().endswith(' stamp') or not image.get('src'):
            continue
        result[stamp_key(alt[:-6])] = image['src']
    return result


def browser_stamps(page):
    page.goto(AC_MILES, wait_until='domcontentloaded', timeout=90_000)
    page.wait_for_function("Array.from(document.images).some(i => /Angling for Perfection! stamp/i.test(i.alt))", timeout=60_000)
    # Source uses an achievement carousel. Read DOM order, not visual position.
    return index_stamps(page.evaluate("Array.from(document.images, i => ({alt:i.alt,src:i.currentSrc || i.src}))"))


def png_bytes(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as img:
        if img.width * img.height > 4_000_000 or min(img.size) < 16:
            raise ValueError('Invalid stamp dimensions')
        img.load()
        img = img.convert('RGBA')
        if not img.getbbox():
            raise ValueError('Blank stamp')
        img.thumbnail((256, 256), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        img.save(output, format='PNG', optimize=True)
        return output.getvalue()


def stamp_png(page, src):
    parsed = urlsplit(src)
    if not (parsed.scheme == 'https' and parsed.hostname in {'acmiles.com','www.acmiles.com'} or src.startswith('data:image/')):
        raise ValueError('Unexpected stamp source')
    # Draw ONLY the original image asset (including SVG if used by the site).
    # Never screenshot the card: its simulated date and stats are separate UI.
    result = page.evaluate('''async src => {
      const image = new Image();
      image.src = src;
      await image.decode();
      if (!image.naturalWidth || !image.naturalHeight) throw Error('Empty stamp');
      const scale = Math.min(1, 256 / Math.max(image.naturalWidth, image.naturalHeight));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
      canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
      canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/png').split(',')[1];
    }''', src)
    return png_bytes(base64.b64decode(result, validate=True))


def prepare(bundle, output, stamps, fetch_stamp, fetch_icon=None):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    manifest = json.loads((bundle/'catalog.json').read_text())
    items = [i for i in manifest['items'] if i['category'] == 'miles']
    if not items or len({stamp_key(i['name']) for i in items}) != len(items):
        raise ValueError('Missing or ambiguous achievement catalog')
    _, mappings, paths = inspect_bundled_data(bundle)
    existing = {(c,n) for c,n,_ in mappings}
    added, matched, missing = {}, {}, {}
    icon_cache = {}
    for item in items:
        name = item['name']
        if ('miles', name) in existing:
            matched[name] = {'kind':'existing'}
            continue
        src = stamps.get(stamp_key(name))
        error = 'No exact completed-stamp image found'
        if src:
            try:
                data = fetch_stamp(src)
                kind, source = 'completed_stamp', AC_MILES
            except Exception as exc:
                data = None
                error = f'Stamp download failed: {exc}'
        else:
            data = None
        if data is None and fetch_icon and name in ICONS:
            url = ICONS[name]
            try:
                if url not in icon_cache:
                    icon_cache[url] = fetch_icon(url)
                data = icon_cache[url]
                kind, source = 'game_icon_fallback', url
            except Exception as exc:
                error += f'; icon download failed: {exc}'
        if data is None:
            missing[name] = error
            continue
        path = f'miles/{item["position"]:03d}-{kind}.png'
        if path in paths or path in added:
            raise ValueError(f'Duplicate artwork path: {path}')
        added[path] = data
        manifest['image_mappings'].append(['miles', name, path])
        matched[name] = {'kind':kind,'source':source,'asset':src if kind=='completed_stamp' and not src.startswith('data:') else source,'path':path}
    output.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle/IMAGE_PACK) as old, zipfile.ZipFile(output/IMAGE_PACK,'w',zipfile.ZIP_DEFLATED) as new:
        for entry in old.infolist():
            new.writestr(entry, old.read(entry.filename))
        for path, data in added.items():
            new.writestr(path, data)
    (output/'catalog.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    inspect_bundled_data(output)
    report = {'total':len(items), 'new_images':len(added), 'completed_stamps':sum(v['kind']=='completed_stamp' for v in matched.values()),
              'game_icon_fallbacks':sum(v['kind']=='game_icon_fallback' for v in matched.values()), 'mapped':len(matched),
              'matches':matched,'missing':missing,'attribution':{'AC Miles':AC_MILES,'Nookipedia':'https://nookipedia.com/wiki/Nook_Miles'}}
    (output/'miles-artwork-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stamps-only', action='store_true', help='Leave missing stamps as placeholders instead of using verified game icons')
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            stamps = browser_stamps(page)
            report = prepare(ROOT/'bundle',args.output,stamps,lambda src: stamp_png(page,src),
                             None if args.stamps_only else lambda url: get_artwork(url,hosts={'dodo.ac'}))
            print(json.dumps(report,indent=2,ensure_ascii=False))
            if not report['new_images'] and report['missing']:
                raise SystemExit('No artwork retrieved; inspect source and audit')
        finally:
            browser.close()
