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


def blank_track(src):
    return bool(re.search(r'awards-\d+-blank', urlsplit(src).path, re.I))


def index_stamps(images):
    """Select the final actual image in DOM order, never a blank stamp track."""
    result = {}
    for image in images:
        alt = image.get('alt', '').strip()
        src = image.get('src', '')
        if not alt.casefold().endswith(' stamp') or not src or blank_track(src):
            continue
        result[stamp_key(alt[:-6])] = src
    return result


# AC Miles builds the colored stamps as layered graphics, with separate SVG
# date text. Its IMG alt tags also describe the blank award tracks as stamps.
# Anchor each search to an exact named track, and require the complete number
# of date-bearing graphics before selecting the last one. Fail closed if the
# page structure changes; never capture a whole achievement card.
STAMP_TARGETS = r"""() => {
  const images = [...document.images];
  const track = i => /awards-(\d+)-blank/i.exec(i.currentSrc || i.src);
  const normalize = s => s.trim().replace(/(?: stamp| achievements path)$/i, '');
  const dateSVGs = root => [...root.querySelectorAll('svg')].filter(svg => {
    if (svg.parentElement?.closest('svg') && root.contains(svg.parentElement.closest('svg'))) return false;
    return !!svg.querySelector('textPath') || [...svg.querySelectorAll('text')].some(t => /\d{1,4}[./-]\d{1,2}[./-]\d{1,4}/.test(t.textContent));
  });
  const graphic = svg => [...svg.querySelectorAll('path,circle,ellipse,rect,polygon,polyline,line,image,use')]
    .some(e => !e.closest('defs,clipPath,mask,pattern,text') && getComputedStyle(e).display !== 'none' &&
      (e.localName === 'image' || e.localName === 'use' || getComputedStyle(e).fill !== 'none' || getComputedStyle(e).stroke !== 'none'));
  const target = (svg, group) => {
    if (graphic(svg)) return svg;
    // The date can be a sibling of the colored stamp artwork. Select only
    // its closest wrapper containing one date and a separate graphic.
    for (let p=svg.parentElement; p && p!==group; p=p.parentElement) {
      if (p.querySelectorAll('img').length && [...p.querySelectorAll('img')].some(track)) break;
      if (dateSVGs(p).length !== 1) break;
      const hasArt = [...p.querySelectorAll('img')].some(i=>!track(i)) ||
        [...p.querySelectorAll('svg')].some(s=>s!==svg && graphic(s)) ||
        [p,...p.querySelectorAll('*')].some(e=>getComputedStyle(e).backgroundImage!=='none');
      if (hasArt && !p.querySelector('h1,h2,h3,h4,button,input')) return p;
    }
    return null;
  };
  const candidates = [], diagnostics = [];
  for (const img of images) {
    const m = track(img);
    if (!m || !/(?: stamp| achievements path)$/i.test(img.alt)) continue;
    const name = normalize(img.alt), count = Number(m[1]);
    let found = false;
    for (let group=img.parentElement; group && group!==document.body; group=group.parentElement) {
      // Do not search across achievements, even if the numbers match.
      const tracks = [...group.querySelectorAll('img')].filter(track);
      if (tracks.some(i=>normalize(i.alt)!==name)) break;
      const svgs = dateSVGs(group);
      if (svgs.length > count) break;
      if (svgs.length !== count) continue;
      const el = target(svgs[count-1], group);
      if (!el) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width<16 || rect.height<16 || rect.width/rect.height>2.5 || rect.height/rect.width>2.5) continue;
      if (el.hasAttribute('data-acnh-stamp')) { found = true; break; }
      const id = 'miles-'+candidates.length;
      el.setAttribute('data-acnh-stamp', id);
      candidates.push({name,id,count,tag:el.localName,visible:!!el.getClientRects().length});
      found = true; break;
    }
    if (!found) diagnostics.push({name,count,src:img.currentSrc||img.src,
      parent:img.parentElement?.outerHTML.slice(0,12000),
      nearby:img.parentElement?.parentElement?.outerHTML.slice(0,24000)});
  }
  return {candidates,diagnostics};
}"""


def capture_stamp(page, candidate):
    """Render just the original stamp graphic, without the card or date text."""
    ident = candidate['id']
    # Hide other elements without changing the original layout. Hide all text
    # inside the stamp; decorative graphics drawn as paths remain untouched.
    css = f"""html,body {{background:transparent!important;}}
      body * {{visibility:hidden!important;}}
      [data-acnh-stamp=\"{ident}\"], [data-acnh-stamp=\"{ident}\"] * {{visibility:visible!important;}}
      [data-acnh-stamp=\"{ident}\"] text, [data-acnh-stamp=\"{ident}\"] text *,
      [data-acnh-stamp=\"{ident}\"] textPath, [data-acnh-stamp=\"{ident}\"] [class*='date' i],
      [data-acnh-stamp=\"{ident}\"] [class*='date' i] * {{visibility:hidden!important;}}"""
    style = page.add_style_tag(content=css)
    try:
        locator = page.locator(f'[data-acnh-stamp="{ident}"]')
        data = locator.screenshot(omit_background=True, animations='disabled', timeout=5000)
        return checked_stamp(data)
    finally:
        style.evaluate('(element) => element.remove()')


def browser_stamps(page, diagnostics_path=None):
    page.goto(AC_MILES, wait_until='domcontentloaded', timeout=90_000)
    page.wait_for_function("Array.from(document.images).some(i => /Angling for Perfection! (stamp|achievements path)/i.test(i.alt))", timeout=60_000)
    page.evaluate('document.fonts.ready')
    found = page.evaluate(STAMP_TARGETS)
    # Also support any truly standalone stamp image assets on the page.
    sources = index_stamps(page.evaluate("Array.from(document.images, i => ({alt:i.alt,src:i.currentSrc || i.src}))"))
    errors = []
    rendered = set()
    for candidate in found['candidates']:
        name = stamp_key(candidate['name'])
        if name in rendered:
            continue
        try:
            data = capture_stamp(page, candidate)
            sources[name] = 'data:image/png;base64,' + base64.b64encode(data).decode('ascii')
            rendered.add(name)
        except Exception as exc:
            errors.append({'name':candidate['name'],'error':str(exc)[:500]})
    if diagnostics_path:
        diagnostics_path.parent.mkdir(parents=True, exist_ok=True)
        diagnostics_path.write_text(json.dumps({**found,'render_errors':errors,
            'rendered':sorted(rendered),'source_keys':sorted(sources)},ensure_ascii=False,indent=2)+'\n')
    return sources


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


def checked_stamp(data):
    from PIL import Image
    data = png_bytes(data)
    with Image.open(io.BytesIO(data)) as image:
        pixels = [p for p in image.convert('RGBA').getdata() if p[3] >= 180]
        if len(pixels) < 25 or not any(min(p[:3]) < 190 for p in pixels):
            raise ValueError('Stamp is empty or only a pale blank track')
    return data


def stamp_png(page, src):
    if blank_track(src):
        raise ValueError('Blank achievement track is not a stamp')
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
    return checked_stamp(base64.b64decode(result, validate=True))


def prepare(bundle, output, stamps, fetch_stamp, fetch_icon=None):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    manifest = json.loads((bundle/'catalog.json').read_text())
    items = [i for i in manifest['items'] if i['category'] == 'miles']
    if not items or len({stamp_key(i['name']) for i in items}) != len(items):
        raise ValueError('Missing or ambiguous achievement catalog')
    _, mappings, paths = inspect_bundled_data(bundle)
    existing = {(c,n):path for c,n,path in mappings}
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
        src = stamps.get(stamp_key(name))
        error = 'No exact completed-stamp image found'
        if src and not blank_track(src):
            try:
                data = checked_stamp(fetch_stamp(src))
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
    from PIL import Image, ImageDraw
    columns, cell_w, cell_h = 7, 160, 116
    sheet = Image.new('RGB',(columns*cell_w, ((len(items)+columns-1)//columns)*cell_h),'#eee9df')
    draw = ImageDraw.Draw(sheet)
    with zipfile.ZipFile(output/IMAGE_PACK) as pack:
        for i,item in enumerate(items):
            name = item['name']; x=(i%columns)*cell_w; y=(i//columns)*cell_h
            match = matched.get(name,{})
            if match.get('path'):
                with Image.open(io.BytesIO(pack.read(match['path']))) as image:
                    image = image.convert('RGBA'); image.thumbnail((90,84)); sheet.paste(image,(x+(cell_w-image.width)//2,y),image)
            draw.text((x+3,y+86),name[:25],fill='black')
            draw.text((x+3,y+100),match.get('kind','missing'),fill='black')
    sheet.save(output/'miles-artwork-preview.png')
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
            stamps = browser_stamps(page, args.output/'miles-source-diagnostics.json')
            report = prepare(ROOT/'bundle',args.output,stamps,lambda src: stamp_png(page,src),
                             None if args.stamps_only else lambda url: get_artwork(url,hosts={'dodo.ac'}))
            print(json.dumps(report,indent=2,ensure_ascii=False))
            if report['missing'] and not report['new_images']:
                raise SystemExit('No additional artwork retrieved; inspect diagnostic and preview artifacts')
        finally:
            browser.close()
