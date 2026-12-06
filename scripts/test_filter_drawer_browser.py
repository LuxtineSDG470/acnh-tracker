"""Real-browser layout regression checks without a running Flask server.

Requires Playwright and Chromium (playwright install chromium, or set
CHROMIUM_PATH to a system executable). Renders the actual collection template.
"""
import os
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'app' / 'static'
ENV = Environment(loader=FileSystemLoader(ROOT / 'app' / 'templates'),
                  autoescape=True, undefined=StrictUndefined)
ENV.globals.update(url_for=lambda endpoint, **kw: (
    '/static/' + kw['filename'] if endpoint == 'static' else '/collection?month=all'),
    get_flashed_messages=lambda **kw: [])
HTML = ENV.get_template('collection.html').render(
    user={'id': 1, 'theme': 'light', 'display_name': 'Tester'}, csrf='token',
    offline_namespace='test', clock_mode='device', effective_clock_zone='America/Chicago', detected_device_zone='America/Chicago', clock_display='Example clock', category='fish', categories={'fish': 'Fish'},
    icons={'fish': 'Fish'}, total_owned=0, overall_total=80, hemisphere='north',
    current_collection_url='/collection', q='', status='all', sort='name',
    month='all', season='all', months=[], total_filtered=0, show_missing_url='/collection', reset_filters_url='/collections/fish?status=missing&month=current',
    facets={'location': ['River', 'Ocean', 'Pond'] * 5},
    selected={'location': ['River']}, items=[], last_page=1).encode()
# Inline the exact shipped assets in a local test fixture. No network server
# or Flask installation is required. Deliberately postpone running app.js.
HTML = (HTML.decode()
        .replace('<link rel="stylesheet" href="/static/style.css">',
                 '<style>' + (STATIC / 'style.css').read_text() + '</style>')
        .replace('<link rel="stylesheet" href="/static/filters-noscript.css">',
                 '<style>' + (STATIC / 'filters-noscript.css').read_text() + '</style>')
        .replace('<script src="/static/clock-utils.js"></script>', '')
        .replace('<script src="/static/clock.js" defer></script>', '')
        .replace('<script src="/static/app.js" defer></script>', ''))

HTML = re.sub(r'<script src="/static/collection-preferences.js"[^>]*></script>', '', HTML)

def start_app(page):
    page.add_script_tag(path=STATIC / 'app.js')
    page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content(HTML)
        drawer = page.locator('#filters')
        toggle = page.locator('#filter-drawer-toggle')
        assert not page.locator('body').evaluate("el => el.classList.contains('filter-drawer-ready')")
        assert drawer.evaluate("el => getComputedStyle(el).display") == 'none'
        assert drawer.bounding_box() is None
        start_app(page)
        assert toggle.get_attribute('aria-expanded') == 'false'
        assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'hidden'
        for width, height in [(1280, 800), (1000, 350), (500, 420), (320, 300)]:
            page.set_viewport_size({'width': width, 'height': height})
            toggle.click()
            assert toggle.get_attribute('aria-expanded') == 'true'
            assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'visible'
            # Expanded sections must contain their contents without clipping.
            assert drawer.evaluate("el => [...el.querySelectorAll('details[open]')].every(d => d.scrollHeight <= d.clientHeight + 2 && getComputedStyle(d).flexShrink === '0')")
            assert drawer.evaluate("el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth + 1")
            apply = drawer.get_by_role('button', name='Apply filters')
            apply.scroll_into_view_if_needed()
            assert drawer.evaluate('el => el.scrollTop > 0')
            rect = apply.bounding_box()
            assert rect['y'] >= 0 and rect['y'] + rect['height'] <= height + 1
            page.keyboard.press('Escape')
            assert toggle.get_attribute('aria-expanded') == 'false'
            assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'hidden'
        # A fresh page also starts closed; backdrop and close button work.
        fresh = browser.new_page(viewport={'width': 800, 'height': 600}, reduced_motion='reduce')
        fresh.set_content(HTML)
        start_app(fresh)
        toggle = fresh.locator('#filter-drawer-toggle')
        assert toggle.get_attribute('aria-expanded') == 'false'
        toggle.click()
        fresh.mouse.click(700, 300)
        assert toggle.get_attribute('aria-expanded') == 'false'
        toggle.click()
        fresh.locator('#filter-drawer-close').click()
        assert toggle.get_attribute('aria-expanded') == 'false'
        assert not errors, errors
        # JavaScript-disabled browsers retain a usable in-page GET form.
        fallback = browser.new_page(java_script_enabled=False)
        fallback.set_content(HTML)
        assert fallback.locator('#filters').is_visible()
        assert not fallback.locator('#filter-drawer-toggle').is_visible()
        assert fallback.get_by_role('button', name='Apply filters').is_visible()
        browser.close()
    print('Filter drawer browser checks passed (delayed initialization, four viewport sizes, fresh page, Escape, backdrop, close button, no-JS fallback).')


if __name__ == '__main__':
    main()
