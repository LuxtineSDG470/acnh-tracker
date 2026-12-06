"""Exercise the shipped clock in Chromium with a simulated device clock."""
import os, json
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
JS = '\n'.join((ROOT/'app/static'/name).read_text() for name in ('clock-utils.js','clock.js'))
SCHEDULE = json.dumps([[[540,960]] for _ in range(12)])
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--no-sandbox'])
    for month, utc_hour, offset in [(1,15,'GMT-06:00'),(7,14,'GMT-05:00')]:
        context = browser.new_context(timezone_id='America/Chicago')
        page = context.new_page()
        page.clock.install(time=datetime(2026,month,5,utc_hour-1,59,30,tzinfo=timezone.utc))
        errors=[]; page.on('pageerror',lambda error:errors.append(str(error)))
        page.set_content(f'''<body data-user="1" data-clock-mode="device" data-clock-zone="America/Chicago" data-device-zone="America/Chicago"><span data-clock-readout></span><span data-clock-source></span><div id="collection-results" data-clock-month="{month}"></div><span id="badge" hidden data-catch-schedule='{SCHEDULE}'>Available now</span></body>''')
        # Navigation is disabled in the test sandbox. Simulate the cookie jar.
        page.evaluate("""() => { let cookie=''; Object.defineProperty(document,'cookie',{get:()=>cookie,set:v=>{cookie=v.split(';')[0]}}); }""")
        page.add_script_tag(content=JS)
        page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")
        assert not page.locator('#badge').is_visible()
        assert offset in page.locator('[data-clock-readout]').inner_text()
        page.clock.fast_forward(60000)
        assert page.locator('#badge').is_visible()
        assert 'acnh_clock_month=' in page.evaluate('document.cookie')
        assert not errors, errors
        context.close()
    browser.close()
print('Browser clock tests passed: CST/CDT offsets, live catch-window transition, device month cookie.')
