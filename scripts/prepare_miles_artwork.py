#!/usr/bin/env python3
"""Prepare Nook Miles postcard artwork; network/browser dependencies are maintenance-only."""
import argparse
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.seed import original_images, IMAGE_PACK, inspect_bundled_data
from scripts.maintenance_source import key, get_artwork

AC_MILES = 'https://acmiles.com/'
# Nookipedia's permanent achievement table explicitly associates these game
# illustrations with the listed achievements. They are fallbacks when a full
# postcard-style completed card is not available.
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


def art_key(name):
    return re.sub(r'[^\w]', '', key(name))


def blank_track(src):
    return bool(re.search(r'awards-\d+-blank', urlsplit(src).path, re.I))


CARD_TARGETS = r"""() => {
  const cards = [], diagnostics = [];
  for (const el of document.querySelectorAll('.achievements .achievement')) {
    const tracks = [...el.querySelectorAll('img.achievement__spaces-svg')];
    const stamps = [...el.querySelectorAll('.achievement__spaces img.stamp__image')];
    const track = tracks[0];
    const name = (track?.alt || '').replace(/ stamp$/i, '').trim();
    const count = Number(/awards-(\d+)-blank/i.exec(track?.currentSrc || track?.src || '')?.[1]);
    const rect = el.getBoundingClientRect();
    const valid = name && tracks.length === 1 && count >= 1 && count <= 6
      && stamps.length === count && stamps.every(i => i.complete && i.naturalWidth > 0
        && !/awards-\d+-blank/i.test(i.currentSrc || i.src)
        && i.alt.trim().replace(/ stamp$/i, '') === name)
      && track.complete && track.naturalWidth > 0
      && el.querySelector('.achievement__title') && rect.width >= 140 && rect.height >= 100
      && rect.width / rect.height > 1.2 && rect.width / rect.height < 2.5;
    if (!valid) { diagnostics.push({name, count, stamps: stamps.length}); continue; }
    const id = 'miles-card-' + cards.length;
    el.setAttribute('data-acnh-card', id);
    cards.push({name,id,count});
  }
  return {candidates:cards,diagnostics};
}"""


def match_source_cards(found, reference):
    """Match live rendered cards through pinned workbook identities and stamp counts."""
    indexed = {}
    for card in found.get('candidates', []):
        normalized = art_key(card['name'])
        if normalized in indexed:
            raise ValueError('Duplicate rendered card: ' + card['name'])
        indexed[normalized] = card
    result = {}
    for row in reference['reference_cards']:
        card = indexed.get(art_key(row['source_name']))
        if card and card['count'] == row['stamps']:
            result[art_key(row['name'])] = card
    return result


def browser_cards(page, diagnostics_path=None, reference_path=ROOT/'bundle'/'miles-postcard-source.json'):
    page.goto(AC_MILES, wait_until='domcontentloaded', timeout=90_000)
    page.wait_for_function("""() => document.querySelectorAll('.achievements .achievement').length >= 84
      && [...document.querySelectorAll('.achievements .achievement img')].every(i => i.complete)""", timeout=90_000)
    page.evaluate('document.fonts.ready')
    found = page.evaluate(CARD_TARGETS)
    reference = json.loads(reference_path.read_text())
    cards = match_source_cards(found, reference)
    if diagnostics_path:
        diagnostics_path.parent.mkdir(parents=True, exist_ok=True)
        diagnostics_path.write_text(json.dumps({**found, 'card_keys': sorted(cards), 'reference': reference}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return cards


def png_bytes(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as img:
        if img.width * img.height > 12_000_000 or min(img.size) < 32:
            raise ValueError('Invalid postcard dimensions')
        img.load()
        img = img.convert('RGBA')
        if not img.getbbox():
            raise ValueError('Blank artwork')
        img.thumbnail((512, 512), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        img.save(output, format='PNG', optimize=True)
        return output.getvalue()


def checked_card(data):
    from PIL import Image
    data = png_bytes(data)
    with Image.open(io.BytesIO(data)) as image:
        pixels = [p for p in image.convert('RGBA').getdata() if p[3] >= 180]
        if len(pixels) < 100:
            raise ValueError('Card is empty')
        colorful = sum(1 for p in pixels if max(p[:3]) - min(p[:3]) > 35 or min(p[:3]) < 190)
        if colorful < max(50, len(pixels) // 50):
            raise ValueError('Artwork appears blank or nearly blank')
    return data


def capture_card(page, candidate):
    # Capture the actual listing card (title, border, paper, background and all
    # stamps), not the blank award track or a stamp. Hide only simulated dates.
    ident = candidate['id']
    style = page.add_style_tag(content="""
      html,body {background:transparent!important;}
      .achievement {transform:none!important;transition:none!important;}
      .achievement .date-svg, .achievement .stamp__date,
      .achievement .achievement__new {visibility:hidden!important;}
    """)
    try:
        locator = page.locator(f'[data-acnh-card="{ident}"]')
        locator.scroll_into_view_if_needed(timeout=10000)
        box = locator.bounding_box()
        if not box or not 1.2 < box['width']/box['height'] < 2.5:
            raise ValueError('Unexpected full card dimensions')
        if locator.locator('.achievement__spaces img.stamp__image').count() != candidate['count']:
            raise ValueError('Incomplete rendered stamps')
        return checked_card(locator.screenshot(omit_background=True, animations='disabled', timeout=15000))
    finally:
        style.evaluate('(element) => element.remove()')


def prepare(bundle, output, cards, fetch_card, fetch_icon=None):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    manifest = json.loads((bundle/'catalog.json').read_text())
    items = [i for i in manifest['items'] if i['category'] == 'miles']
    if not items or len({art_key(i['name']) for i in items}) != len(items):
        raise ValueError('Missing or ambiguous achievement catalog')
    _, mappings, paths = inspect_bundled_data(bundle)
    existing = {(c,n): path for c,n,path in mappings}
    prior_path = bundle/'miles-artwork-audit.json'
    prior_matches = json.loads(prior_path.read_text()).get('matches',{}) if prior_path.is_file() else {}
    added, matched, missing = {}, {}, {}
    icon_cache = {}
    for item in items:
        name = item['name']
        if ('miles', name) in existing:
            path = existing[('miles', name)]
            previous = prior_matches.get(name,{})
            matched[name] = previous if previous.get('path') == path else {'kind':'existing','path':path}
            continue
        card = cards.get(art_key(name))
        error = 'No exact postcard-style completed card found'
        if card:
            try:
                data = checked_card(fetch_card(card))
                kind, source = 'completed_card', AC_MILES
            except Exception as exc:
                data = None
                error = f'Card capture failed: {exc}'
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
        matched[name] = {'kind': kind, 'source': source, 'asset': source, 'path': path}
    output.mkdir(parents=True, exist_ok=True)
    with original_images(bundle) as old, zipfile.ZipFile(output/IMAGE_PACK,'w',zipfile.ZIP_DEFLATED) as new:
        for entry in old.infolist():
            new.writestr(entry, old.read(entry.filename))
        for path, data in added.items():
            new.writestr(path, data)
    (output/'catalog.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    inspect_bundled_data(output)
    report = {
        'total': len(items),
        'new_images': len(added),
        'completed_cards': sum(v['kind'] == 'completed_card' for v in matched.values()),
        'game_icon_fallbacks': sum(v['kind'] == 'game_icon_fallback' for v in matched.values()),
        'mapped': len(matched),
        'matches': matched,
        'missing': missing,
        'missing_full_postcards': [item['name'] for item in items if matched.get(item['name'],{}).get('kind') != 'completed_card'],
        'attribution': {'AC Miles': AC_MILES, 'Nookipedia': 'https://nookipedia.com/wiki/Nook_Miles'},
    }
    (output/'miles-artwork-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    from PIL import Image, ImageDraw
    columns, cell_w, cell_h = 4, 220, 190
    sheet = Image.new('RGB', (columns * cell_w, ((len(items) + columns - 1) // columns) * cell_h), '#eee9df')
    draw = ImageDraw.Draw(sheet)
    with zipfile.ZipFile(output/IMAGE_PACK) as pack:
        for i,item in enumerate(items):
            name = item['name']
            x = (i % columns) * cell_w
            y = (i // columns) * cell_h
            match = matched.get(name,{})
            if match.get('path'):
                with Image.open(io.BytesIO(pack.read(match['path']))) as image:
                    image = image.convert('RGBA')
                    image.thumbnail((160, 120))
                    sheet.paste(image, (x + (cell_w - image.width)//2, y), image)
            draw.text((x+4, y+126), name[:28], fill='black')
            draw.text((x+4, y+144), match.get('kind','missing'), fill='black')
    sheet.save(output/'miles-artwork-preview.png')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stamps-only', action='store_true', help='Compatibility option; postcard-only is now the default')
    parser.add_argument('--allow-legacy-icons', action='store_true', help='Explicit opt-in to legacy icon retrieval for maintenance only')
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={'width': 1600, 'height': 1400}, device_scale_factor=1)
            cards = browser_cards(page, args.output/'miles-source-diagnostics.json')
            report = prepare(ROOT/'bundle', args.output, cards, lambda candidate: capture_card(page, candidate),
                             (lambda url: get_artwork(url, hosts={'dodo.ac'})) if args.allow_legacy_icons and not args.stamps_only else None)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            if report['completed_cards'] < 84:
                raise SystemExit('Fewer than 84 AC Miles cards captured; inspect diagnostic and preview artifacts')
        finally:
            browser.close()
