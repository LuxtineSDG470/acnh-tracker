"""Flask web app implementing the ACNH Tracker requirements in Python."""
from __future__ import annotations

import calendar
from difflib import SequenceMatcher
import io
import zipfile
import functools
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .catalog import CATEGORIES, COLLECTION_GROUPS, EXPANDED, collection_rows
from . import spreadsheet as sheet
from . import variations, villagers, construction, special_npcs, house_exteriors, materials, paradise, supplies
from .identity import display_name, search_names, resolve, alias_index, fossil_progress
from .journal import (GOLDEN, REWARD_GROUPS, REWARD_EVENTS, reward_identity, reward_rows, catalog_event_rows, reconcile_reward_history,
                      milestone_groups, record_milestones, golden_rows, parse_week, parse_turnips)
from .turnips import PATTERNS, parse_options, forecast, previous_prior, advice, selling_window
from .collection_history import HISTORY_SORTS, history_sort, history_label, set_owned, valid_stamp, now_ms, write_history
from .events import INFO as EVENT_INFO, GROUPS as EVENT_GROUPS, LUNAR, calendar_events, recipe_matches, CATALOG_EVENT_TAGS, catalog_event_matches
from .visitors import visitor_calendar, visitor_rows
from .dashboard import CRITTERS, SECTIONS, event_windows, critter_entry, section_rows, catch_recommendations, default_layout, layout_state, save_layout, overview_totals, collection_progress, visibility_modes, collection_visibility
from .database import close_db, get_db, init_db, make_backup, reconcile_rewards
from .seed import install_bundled_data, BUNDLE_DIR
from .artwork_sync import active_path
from .artwork_archives import original_id, local_manifest
from .timezone_utils import timezone_name, local_date, valid_timezone
from .display import (display_metadata, calendar_badges, catch_schedule, window_active)
from .downloads import timestamped_filename
from .restore import MAX_ARCHIVE_BYTES, inspect_complete_backup, restore_complete_backup as apply_complete_backup
from zoneinfo import ZoneInfo
from urllib.parse import unquote

TASKS = [
    ('moneyTree', 'Money tree', '🌱'), ('moneyRock', 'Money rock', '🪨'),
    ('harvestFruit', 'Harvest fruit', '🍎'), ('sellFruit', 'Sell fruit', '🧺'),
    ('turnipPrices', 'Check turnip prices', '📈'), ('nookStop', 'Nook Stop terminal', '🏧'),
    ('fossils', 'Collect fossils', '🦴'), ('messageInABotttle', 'Message in a bottle', '✉️'),
    ('talkToVillagers', 'Talk to villagers', '💬'), ('recyclingBin', 'Recycling bin', '♻️'),
    ('islandVisitors', 'Island visitors', '🏝️'), ('treeFurniture', 'Shake trees for furniture', '🌳'),
]
TASK_KEYS = {k for k, _, _ in TASKS}
ICONS = {'fish':'🐟','bugs':'🦋','deepsea':'🐙','fossil':'🦴','art':'🖼️','diy':'🛠️','garden':'🌱','gyroid':'🎵','music':'🎸','miles':'🏅'}
ICONS.update(dict(zip(('reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','clothing','goods'),('💬','📷','🖼️','🏠','🪵','🧶','🪚','✉️','🪑','👕','🧰'))))
ICONS['villagers'] = '🏡'
ICONS['construction'] = '🌉'
ICONS['special_npcs'] = '👤'
ICONS['house_exteriors'] = '🏠'
ICONS['materials'] = '🪵'
ICONS['paradise'] = '🏖️'
ICONS['supplies'] = '🎁'
MONTHS = list(enumerate(calendar.month_abbr))[1:]
_lock = threading.Lock()
_restore_lock = threading.Lock()


def legacy_miles_icon(category, path):
    """Keep legacy icons on disk without presenting them as full postcards."""
    return category == 'miles' and bool(path) and path.endswith('-game_icon_fallback.png')


def create_app(test_config=None):
    app = Flask(__name__)
    data_dir = Path(os.environ.get('DATA_DIR', '/data'))
    data_dir.mkdir(parents=True, exist_ok=True)
    secret_path = data_dir / '.flask-secret'
    if not secret_path.exists():
        try:
            with secret_path.open('x') as f:
                f.write(secrets.token_hex(48))
            secret_path.chmod(0o600)
        except FileExistsError:
            pass
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY') or secret_path.read_text().strip(),
        DATABASE=str(data_dir / 'tracker.sqlite3'),
        DATA_DIR=str(data_dir),
        MAX_CONTENT_LENGTH=MAX_ARCHIVE_BYTES + 1_000_000,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('SECURE_COOKIES', '0') == '1',
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        ALLOW_REGISTRATION=os.environ.get('ALLOW_REGISTRATION', '1') == '1',
        TIMEZONE=timezone_name(os.environ.get('TZ')),
        OFFLINE_NAMESPACE=hashlib.sha256(secret_path.read_bytes()).hexdigest()[:18],
    )
    if test_config:
        app.config.update(test_config)
    init_db(app.config['DATABASE'])
    seed_result = install_bundled_data(app.config['DATABASE'], app.config['DATA_DIR'])
    app.logger.info('Bundled collection initialization: %s', seed_result)
    sheet.install(app.config['DATABASE'])
    villagers.install(app.config['DATABASE'])
    construction.install(app.config['DATABASE'])
    special_npcs.install(app.config['DATABASE'])
    house_exteriors.install(app.config['DATABASE'])
    materials.install(app.config['DATABASE'])
    paradise.install(app.config['DATABASE'])
    supplies.install(app.config['DATABASE'])
    reconcile_rewards(app.config['DATABASE'])
    app.teardown_appcontext(close_db)

    def device_timezone():
        zone = unquote(request.cookies.get('acnh_device_timezone', ''))
        return zone if valid_timezone(zone) else None

    def user_timezone():
        """Use an account's validated timezone, or the Docker TZ by default."""
        user = getattr(g, 'user', None)
        configured = user['timezone'] if user is not None else None
        return configured if valid_timezone(configured) else (device_timezone() or app.config['TIMEZONE'])

    def local_today():
        return local_date(user_timezone())

    def download_name(stem: str, extension: str) -> str:
        return timestamped_filename(stem, extension, datetime.now(ZoneInfo(user_timezone())))

    def checklist_week(params):
        return min(520, max(0, params.get('week', 0, type=int)))

    def task_day():
        """Manual checklists persist until explicitly reset; automatic are date keyed."""
        if g.user['daily_reset_mode'] == 'manual':
            return 'manual'
        return local_today().isoformat()

    def requires_login(view):
        @functools.wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                if request.path.startswith('/api/'):
                    return jsonify(error='Sign in required'), 401
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return wrapper

    def visible_collections():
        if getattr(g, 'user', None) is None:
            return dict.fromkeys(CATEGORIES, True)
        return collection_visibility(collection_progress(get_db(), g.user['id']), visibility_modes(g.user['collection_visibility']))

    def image_asset(category,name,original=False):
        pref=sheet.preferences(g.user['artwork_preferences']).get(category,'original') if g.user else 'original'
        return sheet.preferred(app.config['DATA_DIR'],category,name,pref,original)

    @app.context_processor
    def context():
        shown = visible_collections()
        return {'categories':CATEGORIES, 'collection_groups':COLLECTION_GROUPS, 'artwork_options':sheet.STYLE_OPTIONS, 'artwork_labels':sheet.STYLE_LABELS, 'artwork_preferences':sheet.preferences(g.user['artwork_preferences']) if g.user else {}, 'visible_collections':shown, 'first_visible_collection':next((cat for cat, visible in shown.items() if visible), None), 'icons':ICONS, 'dashboard_sections':SECTIONS, 'user':getattr(g,'user',None),
                'csrf': session.get('csrf'), 'current_year':local_today().year,
                'offline_namespace':app.config['OFFLINE_NAMESPACE'],
                'effective_clock_zone':user_timezone(),
                'clock_mode': 'manual' if getattr(g, 'user', None) is not None and valid_timezone(g.user['timezone']) else 'device',
                'detected_device_zone':device_timezone() or '',
                'clock_display':datetime.now(ZoneInfo(user_timezone())).strftime('%Y-%m-%d %I:%M:%S %p %Z (UTC%z)')}

    def backup_due(marker):
        try:
            return time.time() - marker.stat().st_mtime > 86400
        except FileNotFoundError:
            return True
        except OSError:
            app.logger.exception('Could not inspect automatic backup marker')
            return False

    @app.before_request
    def load_identity():
        if _restore_lock.locked() and request.endpoint != 'restore_full_backup':
            abort(503, 'Backup restoration in progress. Please try again shortly.')
        session.setdefault('csrf', secrets.token_hex(24))
        g.user = None
        if session.get('uid') is not None:
            g.user = get_db().execute('SELECT * FROM users WHERE id=?', (session['uid'],)).fetchone()
            if g.user is None:
                session.clear()
                session['csrf'] = secrets.token_hex(24)
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            submitted = request.headers.get('X-CSRF-Token') or request.form.get('_csrf')
            if not submitted or not secrets.compare_digest(submitted, session['csrf']):
                abort(400, 'Invalid security token. Refresh the page and try again.')
            # A stale tab must never replay another account's queued actions,
            # even if its request happens to carry a current CSRF token.
            scope_user = request.form.get('offline_user')
            scope_install = request.form.get('offline_install')
            if scope_user is not None or scope_install is not None:
                if (g.user is None or scope_user != str(g.user['id']) or
                    scope_install != app.config['OFFLINE_NAMESPACE']):
                    abort(403, 'Offline account or installation changed.')
        # No scheduler required: a regular Docker health-check request triggers
        # a single rolling daily online backup, including WAL state.
        marker = Path(app.config['DATA_DIR']) / '.last-backup'
        if backup_due(marker):
            if _lock.acquire(blocking=False):
                try:
                    if backup_due(marker):
                        make_backup(app.config['DATABASE'], str(Path(app.config['DATA_DIR']) / 'backups' / 'tracker.sqlite3'))
                        marker.touch()
                except (OSError, sqlite3.Error):
                    app.logger.exception('Automatic database backup failed')
                finally:
                    _lock.release()

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = ("default-src 'self'; img-src 'self' data:; "
            "style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        return response

    @app.errorhandler(413)
    def too_large(e):
        return render_template('notice.html', title='File too large', message='Complete backups may be up to 80 MB; progress files may be up to 1 MB.'), 413

    @app.route('/health')
    def health():
        return 'ok', 200, {'Content-Type':'text/plain; charset=utf-8'}

    @app.route('/register', methods=['GET','POST'])
    def register():
        first = get_db().execute('SELECT COUNT(*) n FROM users').fetchone()['n'] == 0
        if not first and not app.config['ALLOW_REGISTRATION']:
            abort(403)
        if request.method == 'POST':
            name = request.form.get('username','').strip()
            password = request.form.get('password','')
            if not re.fullmatch('[A-Za-z0-9_-]{3,32}', name):
                flash('Username must be 3–32 letters, numbers, underscores or hyphens.', 'error')
            elif len(password) < 12 or len(password) > 256:
                flash('Use a password between 12 and 256 characters.', 'error')
            else:
                try:
                    password_hash = generate_password_hash(password)
                    with get_db() as db:
                        # Serialize the first-account decision with the insert.
                        db.execute('BEGIN IMMEDIATE')
                        first = db.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0
                        if not first and not app.config['ALLOW_REGISTRATION']:
                            abort(403)
                        db.execute('''INSERT INTO users(username,password_hash,display_name,is_admin)
                              VALUES(?,?,?,?)''', (name, password_hash, name, int(first)))
                    flash('Account created. Sign in to begin.', 'success')
                    return redirect(url_for('login'))
                except Exception as exc:
                    if 'UNIQUE constraint failed' not in str(exc):
                        raise
                    flash('That username is already taken.', 'error')
        return render_template('auth.html', mode='register', first=first)

    @app.route('/login', methods=['GET','POST'])
    def login():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            row = get_db().execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
            if row and check_password_hash(row['password_hash'], password):
                session.clear()
                session['uid'] = row['id']
                session['csrf'] = secrets.token_hex(24)
                session.permanent = True
                return redirect(url_for('index'))
            flash('Invalid username or password.', 'error')
        return render_template('auth.html', mode='login')

    @app.post('/logout')
    @requires_login
    def logout():
        session.clear()
        return redirect(url_for('login'))

    @app.get('/')
    @requires_login
    def index():
        if g.user['landing_page'] == 'collection':
            category = next((cat for cat, shown in visible_collections().items() if shown), None)
            if category: return redirect(url_for('collection', category=category))
        return render_island_dashboard()

    @app.get('/overview')
    @requires_login
    def overview():
        return render_island_dashboard()

    def dashboard_model(day):
        hemi = g.user['hemisphere']
        windows = []
        calendar = event_windows(day, hemi)
        for event in calendar:
            start, end = event['start'], event['end']
            anchor = 'event-' + event['key'] + ('' if event['key'] == 'nature' else '-' + start.isoformat())
            # Link to the event's actual year even for windows spanning New Year.
            link = url_for('events', year=start.year, status='all', group=event['group']) + '#' + anchor
            windows.append(dict(name=event['title'], icon=event['icon'], group=event['group'],
                                start=start.isoformat(), end=end.isoformat(), url=link,
                                note=event['description'], hours=event['hours'],
                                recipe_url=url_for('event_recipes', event_key=event['key']) if event['recipe'] else None))
        critters = []
        for row in get_db().execute('''SELECT c.category,c.name,c.metadata,
                EXISTS(SELECT 1 FROM catalog_images i WHERE i.category=c.category AND i.name=c.name) AS has_image
                FROM catalog_items c
                WHERE c.category IN ('fish','bugs','deepsea') AND NOT EXISTS
                (SELECT 1 FROM owned_items o WHERE o.user_id=? AND o.category=c.category AND o.name=c.name)
                ORDER BY CASE c.category WHEN 'fish' THEN 0 WHEN 'bugs' THEN 1 ELSE 2 END,c.name COLLATE NOCASE''', (g.user['id'],)):
            meta=json.loads(row['metadata'])
            item = critter_entry(row['category'], display_name(row['name'],meta), meta, hemi)
            item.update(icon=ICONS[row['category']], note=CATEGORIES[row['category']],
                        image_url=url_for('item_artwork', category=row['category'], name=row['name']) if row['has_image'] or image_asset(row['category'],row['name']) else None,
                        url=url_for('collection', category=row['category'], q=row['name'], month='all', status='missing'))
            critters.append(item)
        collection_stats = collection_progress(get_db(), g.user['id'])
        return dict(events=windows, critters=critters, year=day.year, hemisphere=hemi, stats=collection_stats,
                    overview=overview_totals(collection_stats), visibility=collection_visibility(collection_stats, visibility_modes(g.user['collection_visibility'])), visitors=visitor_calendar(day, calendar))

    @app.get('/today')
    @requires_login
    def island_today():
        # Legacy bookmarks and opening-page preferences still resolve to the merged page.
        return render_island_dashboard()

    def render_island_dashboard():
        now = datetime.now(ZoneInfo(user_timezone()))
        model = dashboard_model(now.date())
        state = layout_state(get_db(), g.user['id'])
        layout = state['layout'] or default_layout()
        labels = {key: (key, label, icon) for key, label, icon in SECTIONS}
        collection_stats = model['stats']
        minute = now.hour*60+now.minute
        response = app.make_response(render_template('home.html', dashboard=model,
            sections=[labels[key] for key in layout['order'] if key != 'catch'],
            layout_state=state, layout=layout, rows=section_rows(model, now.date()),
            recommendations=catch_recommendations(model, now.date(), minute),
            visitors=visitor_rows(model, now.date(), minute),
            dashboard_day=now.date(), hemisphere=g.user['hemisphere'], stats=collection_stats,
            **{f'overview_{key}': value for key, value in model['overview'].items()}))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.route('/api/today/layout', methods=['GET', 'PUT'])
    @requires_login
    def island_today_layout():
        uid = g.user['id']
        status = 200
        if request.method == 'PUT':
            if request.content_length is None or request.content_length > 4096:
                return jsonify(error='Invalid layout size'), 400
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict) or set(payload) != {'layout', 'revision'}:
                return jsonify(error='Invalid layout request'), 400
            try:
                saved, state = save_layout(get_db(), uid, payload['layout'], payload['revision'])
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
            status = 200 if saved else 409
        else:
            state = layout_state(get_db(), uid)
        response = jsonify(state)
        response.headers['Cache-Control'] = 'no-store'
        return response, status

    @app.get('/api/today')
    @requires_login
    def island_today_data():
        day = local_today()
        try:
            requested = datetime.strptime(request.args.get('date', ''), '%Y-%m-%d').date()
            if 2001 <= requested.year <= 2060:
                day = requested
        except ValueError:
            pass
        response = jsonify(dashboard_model(day))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/collections/<category>')
    @requires_login
    def collection(category):
        if category not in CATEGORIES:
            abort(404)
        reset_params = {'status': 'missing'}
        if category in CRITTERS:
            reset_params['month'] = 'current'
        reset_filters_url = url_for('collection', category=category, **reset_params)
        if request.args.get('reset') == '1':
            return redirect(reset_filters_url)
        items = [dict(r) | {'meta': display_metadata(category, json.loads(r['metadata']))}
                 for r in collection_rows(get_db(), g.user['id'], category)]
        skeletons = fossil_progress(items) if category == 'fossil' else []
        variant_progress = variations.progress(get_db(),g.user['id'],category) if g.user['track_variations'] else {}
        variant_totals = variations.totals(variant_progress)
        variant_filter = request.args.get('variation','all') if variant_progress else 'all'
        if variant_filter not in ('all','missing','complete'):
            variant_filter = 'all'
        overall_total = len(items)
        total_owned = sum(item['owned'] for item in items)
        # A filter within one property allows multiple selected values (OR).
        # Selections across different properties are combined (AND).
        facet_fields = ('location', 'rarity', 'size', 'movement', 'type', 'kind', 'sources')
        def facet_values(item, field):
            value = item['meta'].get(field)
            if field == 'sources' and isinstance(value, list):
                return [str(v) for v in value if isinstance(v, str) and v]
            return [value] if isinstance(value,str) and value else []
        facets = {key: sorted({v for item in items for v in facet_values(item,key)}, key=str.casefold)
                  for key in facet_fields}
        selected = {key: request.args.getlist(key)[:30] for key in facets}
        selected = {key: [v for v in dict.fromkeys(values) if v in facets[key]]
                    for key,values in selected.items()}
        q = request.args.get('q', '').strip().casefold()[:100]
        this_moment = datetime.now(ZoneInfo(user_timezone()))
        month_choice = request.args.get('month', reset_params.get('month', 'all'))
        clock_month = unquote(request.cookies.get('acnh_clock_month', '')).rsplit('|', 1)
        automatic_month = str(this_moment.month)
        if len(clock_month) == 2 and clock_month[0] == user_timezone() and clock_month[1] in [str(x) for x in range(1,13)]:
            automatic_month = clock_month[1]
        month = automatic_month if month_choice == 'current' else month_choice
        if month not in [str(x) for x in range(1,13)] + ['all']:
            month = month_choice = 'all'
        status = request.args.get('status', 'all' if variant_filter != 'all' else reset_params['status'])
        season = request.args.get('season','all')
        order = request.args.get('sort', 'catalog')
        if order in HISTORY_SORTS:
            status = 'all' if order == 'changed_recent' else 'owned'
            month = month_choice = 'all'
            season = 'all'
        hemi = request.args.get('hemisphere', g.user['hemisphere'])
        if hemi not in ('north','south'):
            hemi = g.user['hemisphere']
        selected_month = int(month) if month != 'all' else this_moment.month
        # Separate current real-time availability from the selected calendar month.
        minute = this_moment.hour * 60 + this_moment.minute
        for item in items:
            item['badges'] = (calendar_badges(item['meta'], hemi, selected_month)
                if month != 'all' else {'year_round': False, 'new': False, 'leaving': False})
            if category in CRITTERS:
                item['catch_schedule'] = catch_schedule(item['meta'], hemi)
                item['available_now'] = window_active(item['catch_schedule'][this_moment.month-1], minute)
                override = item['meta'].get('time_by_month', {}).get(hemi, {})
                if override:
                    item['meta']['seasonal_hours_note'] = '; '.join(f'{calendar.month_abbr[int(m)]}: {hours}' for m,hours in override.items())
        def include(item):
            m = item['meta']
            if q:
                terms = search_names(item['name'],m)
                clean = [value.casefold() for value in terms if value]
                if not any(q in value for value in clean):
                    # Small spelling errors should not hide otherwise matching items.
                    # Require a strong match to an entire title or individual word.
                    words = [word for value in clean for word in value.split()]
                    if len(q) < 4 or not any(SequenceMatcher(None, q, value).ratio() >= .78
                                                    for value in clean + words):
                        return False
            if not variations.matches(variant_progress.get(item['name']),variant_filter):
                return False
            if status == 'missing' and item['owned'] or status == 'owned' and not item['owned']:
                return False
            if any(chosen and not set(facet_values(item, field)).intersection(chosen)
                   for field,chosen in selected.items()):
                return False
            months = m.get('months',{}).get(hemi) if isinstance(m.get('months'),dict) else None
            if month != 'all' and isinstance(months,str) and len(months) == 12:
                n = int(month)-1
                if months[n] != '1': return False
                if season == 'new' and months[(n-1)%12] == '1': return False
                if season == 'leaving' and months[(n+1)%12] == '1': return False
            elif season in ('new','leaving'):
                return False
            return True
        items = [item for item in items if include(item)]
        if order in HISTORY_SORTS:
            items = [item for item in items if item['changed_at'] is not None or item['owned']]
            history_sort(items, order)
        elif order == 'price_high': items.sort(key=lambda i: (-(i['price'] or 0), i['name'].casefold()))
        elif order == 'price_low': items.sort(key=lambda i: ((i['price'] or 0), i['name'].casefold()))
        elif order == 'catalog': items.sort(key=lambda i: (i['position'],i['name'].casefold()))
        else: items.sort(key=lambda i: display_name(i['name'],i['meta']).casefold())
        total_filtered = len(items)
        # DIY has hundreds of recipes. Keep filters server-side and show the
        # first 60, with progressive 'Show more' and optional 'Show all'.
        # This avoids page hopping and still works when JavaScript is disabled.
        # Only propagate actual filter parameters; arbitrary query keys can
        # collide with url_for's category or reserved keyword arguments.
        filter_keys = ('q', 'month', 'status', 'season', 'sort', 'hemisphere', 'variation', *facet_fields)
        page_params = {key: request.args.getlist(key) for key in filter_keys if key in request.args}
        if order in HISTORY_SORTS:
            page_params.update(status=[status], month=['all'], season=['all'])
        diy_more_url = diy_all_url = None
        if category == 'diy' or category in EXPANDED:
            try:
                limit = int(request.args.get('limit', '60'))
            except (ValueError, OverflowError):
                limit = 60
            limit = max(60, min(limit, 2000))
            if request.args.get('view') == 'all':
                limit = total_filtered
            items = items[:limit]
            if len(items) < total_filtered:
                diy_more_url = url_for('collection', category=category,
                                       limit=min(limit + 60, total_filtered), **page_params)
                diy_all_url = url_for('collection', category=category, view='all', **page_params)
        # Resolve local files and format history only for the cards being rendered.
        zone = user_timezone()
        for item in items:
            item['image'] = bool(item['image'] or image_asset(category,item['name'])) and not legacy_miles_icon(category, item['image_path'])
            item['history_label'] = history_label(item, zone)
            item['variation_progress'] = variant_progress.get(item['name'])
            if category == 'art':
                item['artwork_variants'] = sheet.local_variants(app.config['DATA_DIR'],category,item['name'])
        diy_displayed = len(items) if category == 'diy' or category in EXPANDED else None
        missing_params = dict(page_params)
        missing_params['status'] = ['all' if status == 'missing' else 'missing']
        show_missing_url = url_for('collection', category=category, **missing_params)
        selected_month_name = calendar.month_name[selected_month]
        seasonal_items, year_round_items, paintings, sculptures = [], [], [], []
        if month != 'all' and category in CRITTERS:
            for item in items:
                (year_round_items if item['badges']['year_round'] else seasonal_items).append(item)
        if category == 'art' and order not in HISTORY_SORTS:
            for item in items:
                (sculptures if item['meta'].get('kind') == 'Sculpture' else paintings).append(item)
        return render_template('collection.html', category=category, items=items,
            current_collection_url=url_for('collection', category=category),
            available_now_items=seasonal_items, always_available_items=year_round_items,
            paintings=paintings, sculptures=sculptures, current_month_name=selected_month_name,
            facets=facets, q=request.args.get('q','')[:100], month=month, month_choice=month_choice, status=status,
            selected=selected, season=season, sort=order, total_filtered=total_filtered,
            diy_displayed=diy_displayed, diy_more_url=diy_more_url, diy_all_url=diy_all_url,
            overall_total=overall_total, total_owned=total_owned, skeletons=skeletons,
            variation_totals=variant_totals, variation_filter=variant_filter,
            months=MONTHS, hemisphere=hemi, show_missing_url=show_missing_url,
            reset_filters_url=reset_filters_url, history_sorting=order in HISTORY_SORTS,
            golden=golden_rows(get_db(),g.user['id']) if category=='diy' else None)

    @app.post('/collection/set')
    @requires_login
    def set_collection():
        category = request.form.get('category','')
        name = request.form.get('name','')
        have = request.form.get('have') == '1'
        if category not in (*CATEGORIES, 'reward') or not name or len(name) > 200:
            abort(400)
        if category == 'reward':
            if name not in REWARD_EVENTS: abort(404)
            category,name = reward_identity(get_db(),name)
        else:
            name=resolve(get_db(),category,name)
            if name is None: abort(404)
        db = get_db()
        expected = request.form.get('expected_changed_at')
        if expected is not None:
            expected = valid_stamp(expected)
            if expected is None:
                abort(400)
        with db:
            db.execute('BEGIN IMMEDIATE')
            uid = g.user['id']
            before = milestone_groups(db, uid, category, name)
            record_milestones(db, uid, before)
            result = set_owned(db, uid, category, name, have, request.form.get('changed_at'), expected)
            achievements = record_milestones(db, uid, milestone_groups(db, uid, category, name), True) if have and not result.get('conflict') else []
        if request.headers.get('Accept') == 'application/json':
            return jsonify(ok=True, **result, history_label=history_label(result, user_timezone()), milestones=achievements)
        for message in achievements: flash(message, 'success')
        event_key = request.form.get('event_key')
        if event_key in EVENT_INFO and (
            category == 'diy' or any(
                reward_identity(db, reward) == (category, name)
                for reward in REWARD_GROUPS.get(event_key, ())
            )
        ):
            return redirect(url_for('event_recipes',event_key=event_key))
        if event_key in EVENT_INFO and category in CATEGORIES:
            row = db.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?',(category,name)).fetchone()
            if row and catalog_event_matches(json.loads(row[0]),event_key):
                return redirect(url_for('event_recipes',event_key=event_key))
        if request.form.get('detail') == '1' and category in CATEGORIES: return redirect(url_for('collectible_detail',category=category,name=name))
        if category == 'reward': return redirect(url_for('event_recipes',event_key=REWARD_EVENTS[name][0]))
        return redirect(url_for('collection', category=category))

    @app.get('/checklist')
    @requires_login
    def checklist():
        day = task_day()
        rows = get_db().execute('SELECT task_key FROM daily_tasks WHERE user_id=? AND day=?',
                                (g.user['id'],day)).fetchall()
        done = {r['task_key'] for r in rows}
        tree = get_db().execute('''SELECT day, outcome FROM money_tree_journal
                  WHERE user_id=? ORDER BY day DESC LIMIT 35''',(g.user['id'],)).fetchall()
        week = checklist_week(request.args)
        end_date = local_today() - timedelta(days=week * 7)
        timeline_start = (end_date - timedelta(days=6)).isoformat()
        timeline_end = end_date.isoformat()
        timeline_rows = get_db().execute('''SELECT day, outcome FROM money_tree_journal WHERE user_id=? AND day BETWEEN ? AND ?''',
                                         (g.user['id'], timeline_start, timeline_end)).fetchall()
        entries = {r['day']: r['outcome'] for r in timeline_rows}
        timeline = []
        for count in range(6, -1, -1):
            date = end_date - timedelta(days=count)
            key = date.isoformat()
            timeline.append({'day': key, 'label': date.strftime('%a, %b ') + str(date.day),
                             'outcome': entries.get(key, 'unknown')})
        # Timeline is a record of observations, not a fertile-day prediction.
        return render_template('checklist.html', today=local_today().isoformat(),
                               reset_mode=g.user['daily_reset_mode'], user_timezone=user_timezone(),
                               tasks=TASKS, done=done,
                               journal=tree, timeline=timeline, week=week)

    @app.post('/checklist/task')
    @requires_login
    def task_update():
        key = request.form.get('task','')
        if key not in TASK_KEYS:
            abort(400)
        day = task_day()
        with get_db():
            if request.form.get('done') == '1':
                get_db().execute('INSERT OR IGNORE INTO daily_tasks VALUES(?,?,?)',(g.user['id'],day,key))
            else:
                get_db().execute('DELETE FROM daily_tasks WHERE user_id=? AND day=? AND task_key=?',
                                 (g.user['id'],day,key))
        if request.headers.get('Accept') == 'application/json':
            return jsonify(ok=True)
        return redirect(url_for('checklist'))

    @app.post('/checklist/reset')
    @requires_login
    def checklist_reset():
        with get_db():
            get_db().execute('DELETE FROM daily_tasks WHERE user_id=? AND day=?',
                             (g.user['id'],task_day()))
        flash('Checklist cleared.' if g.user['daily_reset_mode'] == 'manual'
              else 'Today’s checklist has been reset.', 'success')
        return redirect(url_for('checklist'))

    @app.post('/checklist/tree')
    @requires_login
    def tree_update():
        day = request.form.get('day',str(local_today()))
        outcome = request.form.get('outcome','')
        try:
            day_date = datetime.strptime(day,'%Y-%m-%d').date()
            if abs((day_date-local_today()).days)>3660:
                raise ValueError('Too far from current date')
        except ValueError: abort(400)
        if outcome not in ('fertile','normal','unknown','remove'):
            abort(400)
        with get_db():
            if outcome == 'remove':
                get_db().execute('DELETE FROM money_tree_journal WHERE user_id=? AND day=?',
                                 (g.user['id'],day))
            else:
                get_db().execute('''INSERT INTO money_tree_journal VALUES (?,?,?)
                      ON CONFLICT(user_id,day) DO UPDATE SET outcome=excluded.outcome''',
                      (g.user['id'],day,outcome))
        week = checklist_week(request.form)
        return redirect(url_for('checklist', week=week) if week else url_for('checklist'))

    @app.post('/checklist/tree-extend')
    @requires_login
    def tree_extend():
        """Add the next observation date or remove the latest logged date."""
        action = request.form.get('action')
        if action not in ('add', 'remove'):
            abort(400)
        row = get_db().execute('SELECT MAX(day) AS last_day FROM money_tree_journal WHERE user_id=?',
                               (g.user['id'],)).fetchone()
        last = row['last_day'] if row else None
        if action == 'add':
            day = (datetime.strptime(last, '%Y-%m-%d').date() + timedelta(days=1)
                   if last else local_today())
            if abs((day - local_today()).days) > 3660:
                flash('The observation date is outside the supported range.', 'error')
            else:
                with get_db():
                    get_db().execute('INSERT OR IGNORE INTO money_tree_journal(user_id,day,outcome) VALUES(?,?,?)',
                                     (g.user['id'], day.isoformat(), 'unknown'))
                flash(f'Added observation day {day.isoformat()}.', 'success')
        elif last:
            with get_db():
                get_db().execute('DELETE FROM money_tree_journal WHERE user_id=? AND day=?',
                                 (g.user['id'], last))
            flash(f'Removed latest observation day {last}.', 'success')
        else:
            flash('No observation days to remove.', 'error')
        return redirect(url_for('checklist'))

    @app.get('/events')
    @requires_login
    def events():
        today = local_today()
        try:
            year = int(request.args.get('year', today.year))
        except (ValueError, OverflowError):
            year = today.year
        year = year if 2001 <= year <= 2060 else today.year
        try:
            month = int(request.args.get('month', 0))
        except (ValueError, OverflowError):
            month = 0
        month = month if 1 <= month <= 12 else 0
        group = request.args.get('group', 'all')
        if group not in EVENT_GROUPS:
            group = 'all'
        status = request.args.get('status', 'upcoming' if year == today.year and not month else 'all')
        if status not in ('all', 'active', 'upcoming'):
            status = 'all'
        return render_template('events.html', event_rows=calendar_events(year,g.user['hemisphere'],today,month,group),
                               event_groups=EVENT_GROUPS, event_year=year, event_month=month,
                               event_group=group, event_status=status, event_today=today.isoformat(),
                               event_years=sorted(set(range(min(today.year,year)-2,max(today.year,year)+4)) & set(range(2001,2061))),
                               event_months=list(enumerate(calendar.month_name))[1:], lunar_supported=year in LUNAR,
                               hemisphere=g.user['hemisphere'], reward_groups=REWARD_GROUPS, catalog_event_tags=CATALOG_EVENT_TAGS)

    @app.get('/events/nature')
    @requires_login
    def nature():
        return redirect(url_for('events',month=4,group='shopping',status='all')+'#event-nature')

    def render_event_recipes(event_key):
        event = EVENT_INFO.get(event_key)
        if not event:
            abort(404)
        items = []
        materials = {}
        for r in collection_rows(get_db(), g.user['id'], 'diy'):
            m = json.loads(r['metadata'])
            if not event['recipe'] or not recipe_matches(m,event['recipe']):
                continue
            item = dict(r) | {'meta':display_metadata('diy',m)}
            item['history_label'] = history_label(item, user_timezone())
            items.append(item)
            for entry in m.get('materials') or []:
                if not isinstance(entry,dict): continue
                name, qty = str(entry.get('name','')), entry.get('quantity',0)
                if name and isinstance(qty,(int,float)):
                    materials[name] = materials.get(name,0) + qty
        recipe_names = {item['name'] for item in items}
        rewards = []
        curated = reward_rows(get_db(), g.user['id'], event_key, user_timezone())
        linked = catalog_event_rows(get_db(), g.user['id'], event_key, user_timezone(),
                                    excluded=[*REWARD_GROUPS.get(event_key, ()), *(r['name'] for r in curated)])
        for reward in curated + linked:
            category, name = reward['category'], reward['name']
            if category == 'diy' and name in recipe_names:
                continue
            if category in CATEGORIES and not reward['image']:
                reward['image'] = bool(image_asset(category, name))
            rewards.append(reward)
        return render_template('event_recipes.html', event=event, items=items,
                               materials=sorted(materials.items()), hemisphere=g.user['hemisphere'],
                               rewards=rewards)

    @app.get('/events/bunny')
    @requires_login
    def bunny():
        return render_event_recipes('bunny')

    @app.get('/events/recipes/<event_key>')
    @requires_login
    def event_recipes(event_key):
        return render_event_recipes(event_key)

    @app.get('/search')
    @requires_login
    def global_search():
        q = request.args.get('q','').strip()[:100]
        found = []
        if q:
            db = get_db()
            for category in CATEGORIES:
                for row in collection_rows(db,g.user['id'],category):
                    name = row['name']; meta=json.loads(row['metadata'])
                    if q.casefold() in ' '.join(search_names(name,meta)+['golden fishing rod' if name=='Golden rod' and category=='diy' else '']).casefold():
                        found.append(dict(name=display_name(name,meta), full_name=meta.get('full_name'), category=CATEGORIES[category], owned=row['owned'], image=bool(row['image'] or image_asset(category,name)) and not legacy_miles_icon(category,row['image_path']), is_achievement=category=='miles',
                            url=url_for('collectible_detail',category=category,name=name),
                            artwork=url_for('item_artwork',category=category,name=name)))
            for name,keys in REWARD_EVENTS.items():
                if q.casefold() in name.casefold() and reward_identity(db,name)[0]=='reward':
                    owned=db.execute("SELECT 1 FROM owned_items WHERE user_id=? AND category='reward' AND name=?",(g.user['id'],name)).fetchone()
                    found.append(dict(name=name,category='Event reward',owned=bool(owned),image=False,url=url_for('event_recipes',event_key=keys[0])))
            found.sort(key=lambda r:(not r['name'].casefold().startswith(q.casefold()),r['name'].casefold()))
        return render_template('journal.html', mode='search', query=q, found=found[:100], total=len(found))

    @app.get('/collectible/<category>/<path:name>')
    @requires_login
    def collectible_detail(category,name):
        if category not in CATEGORIES: abort(404)
        name=resolve(get_db(),category,name)
        if name is None: abort(404)
        row=next((r for r in collection_rows(get_db(),g.user['id'],category) if r['name']==name),None)
        if row is None: abort(404)
        item=dict(row)|{'meta':display_metadata(category,json.loads(row['metadata']))}
        item['image']=bool(item['image'] or image_asset(category,name)) and not legacy_miles_icon(category,item['image_path'])
        item['artwork_variants'],item['hidden_artwork_previews']=variations.gallery(app.config['DATA_DIR'],category,name)
        item['history_label']=history_label(item,user_timezone())
        item['variation_options'] = variations.rows(get_db(),g.user['id'],category,name,app.config['DATA_DIR']) if g.user['track_variations'] else []
        item['variation_available'] = bool(variations.options(category,name))
        hemi=g.user['hemisphere']
        if category in CRITTERS:
            moment=datetime.now(ZoneInfo(user_timezone()))
            item['catch_schedule']=catch_schedule(item['meta'],hemi)
            item['available_now']=window_active(item['catch_schedule'][moment.month-1],moment.hour*60+moment.minute)
            item['badges']=calendar_badges(item['meta'],hemi,moment.month)
        return render_template('journal.html',mode='detail',item=item,category=category,hemisphere=hemi)

    @app.post('/collection/variation')
    @requires_login
    def set_variation():
        # A previously queued action may finish after the preference is turned
        # off or the variation is retired. The account scope is checked above.
        replay = request.form.get('offline_user') is not None
        if not g.user['track_variations'] and not replay:
            abort(403)
        category=request.form.get('category','')
        name=request.form.get('name','')
        key=request.form.get('variant_id','')
        have=request.form.get('have')
        raw_stamp=request.form.get('changed_at')
        stamp=valid_stamp(raw_stamp)
        if (category not in variations.CATEGORIES or have not in ('0','1') or
            not name or len(name)>200 or len(key)!=64 or
            ((raw_stamp is not None or replay) and stamp is None)):
            abort(400)
        db=get_db()
        original_name=name
        name=resolve(db,category,name)
        if name is None and replay:
            name=original_name
        if name is None or not variations.resolve_key(category,name,key,include_retired=replay):
            abort(404)
        with db:
            db.execute('BEGIN IMMEDIATE')
            result=variations.set_owned(db,g.user['id'],category,name,key,have=='1',
                                        stamp,ordered=raw_stamp is not None,include_retired=replay)
        if request.headers.get('Accept') == 'application/json':
            return jsonify(ok=True, **result)
        return redirect(url_for('collectible_detail',category=category,name=name)+'#variations')

    @app.post('/golden-progress')
    @requires_login
    def golden_progress():
        tool=request.form.get('tool','')
        if tool not in GOLDEN or GOLDEN[tool][2]: abort(400)
        value=request.form.get('progress',type=int)
        if value is None or not 0<=value<=GOLDEN[tool][1]: abort(400)
        db=get_db()
        with db:
            db.execute('INSERT INTO golden_progress VALUES(?,?,?) ON CONFLICT(user_id,tool) DO UPDATE SET progress=excluded.progress',(g.user['id'],tool,value))
        return redirect(url_for('collection',category='diy')+'#golden-tools')

    @app.route('/turnips',methods=['GET','POST'])
    @requires_login
    def turnips():
        moment=datetime.now(ZoneInfo(user_timezone()))
        today=moment.date() - timedelta(days=int(moment.hour<5))
        try: week=parse_week(request.values.get('week'),today)
        except (ValueError,OverflowError): abort(400,'Invalid journal week')
        db=get_db(); uid=g.user['id']; key=week.isoformat()
        row=db.execute('SELECT buy,quantity,prices,previous_pattern,first_buy FROM turnip_weeks WHERE user_id=? AND week=?',(uid,key)).fetchone()
        if request.method=='POST':
            try:
                buy,quantity,prices=parse_turnips(request.form)
                hint,first=parse_options(request.form)
            except ValueError as exc:
                flash(str(exc),'error'); return redirect(url_for('turnips',week=key))
            # The advisor does not need purchase quantities. Keep old records intact.
            if 'quantity' not in request.form and row: quantity=row[1]
            with db:
                db.execute('''INSERT INTO turnip_weeks(user_id,week,buy,quantity,prices,previous_pattern,first_buy)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,week) DO UPDATE SET buy=excluded.buy,
                    quantity=excluded.quantity,prices=excluded.prices,previous_pattern=excluded.previous_pattern,
                    first_buy=excluded.first_buy''',(uid,key,buy,quantity,json.dumps(prices),hint,first))
            flash('Turnip advisor updated.','success')
            return redirect(url_for('turnips',week=key))
        buy,prices,hint,first=(row[0],json.loads(row[2]),row[3],row[4]) if row else (None,[None]*12,None,0)
        prior,prior_label=previous_prior(db,uid,week,hint)
        has_data=buy is not None or first or any(p is not None for p in prices)
        result=forecast(buy,prices,prior,first) if has_data else None
        days=(today-week).days
        active=0<=days<=6
        slot,quote_open=selling_window(moment,week)
        recommendation=advice(result,slot,prices,quote_open) if active else None
        return render_template('journal.html',mode='turnips',week=week,previous=week-timedelta(days=7),following=week+timedelta(days=7),
            buy=buy,prices=prices,hint=hint,first=first,patterns=PATTERNS,prior_label=prior_label,
            has_data=has_data,forecast=result,recommendation=recommendation,current_slot=slot,forecast_time=moment.strftime('%a %I:%M %p %Z'),deadline=week+timedelta(days=6),active=active)

    @app.route('/settings',methods=['GET','POST'])
    @requires_login
    def settings():
        if request.method == 'POST':
            hemi = request.form.get('hemisphere')
            theme = request.form.get('theme')
            chosen_timezone = request.form.get('timezone', '').strip()
            reset_mode = request.form.get('daily_reset_mode', 'automatic')
            landing_page = request.form.get('landing_page', g.user['landing_page'])
            if landing_page not in ('overview','today','collection'):
                abort(400)
            if landing_page == 'today':
                landing_page = 'overview'
            if hemi not in ('north','south') or theme not in ('light','dark') or reset_mode not in ('automatic','manual'):
                abort(400)
            if chosen_timezone and not valid_timezone(chosen_timezone):
                flash('Invalid time zone. Use an IANA name such as America/New_York or Europe/London.', 'error')
                return redirect(url_for('settings'))
            old_mode = g.user['daily_reset_mode']
            current_day = task_day()
            # Preserve today's checked tasks across a mode switch; historical
            # date-keyed rows are never deleted by this preference change.
            if reset_mode == 'manual':
                new_day = 'manual'
            else:
                new_day = local_date(chosen_timezone or device_timezone() or app.config['TIMEZONE']).isoformat()
            modes = visibility_modes(g.user['collection_visibility'])
            if request.form.get('collection_visibility_present') == '1':
                modes = {cat: request.form.get('visibility_'+cat, modes[cat] if cat in ('villagers','construction','special_npcs','house_exteriors','materials','paradise','supplies') else 'auto') for cat in CATEGORIES}
                if any(mode not in ('auto','show','hide') for mode in modes.values()): abort(400)
            track_variations = int(g.user['track_variations'])
            if request.form.get('variation_preferences_present') == '1':
                track_variations = int(request.form.get('track_variations') == '1')
            artwork_prefs=sheet.preferences(g.user['artwork_preferences'])
            if request.form.get('artwork_preferences_present')=='1':
                artwork_prefs=sheet.preferences(json.dumps({cat:request.form.get('artwork_'+cat) for cat in sheet.STYLE_OPTIONS}))
            with get_db():
                if new_day != current_day and reset_mode != old_mode:
                    get_db().execute('''INSERT OR IGNORE INTO daily_tasks(user_id,day,task_key)
                        SELECT user_id,?,task_key FROM daily_tasks WHERE user_id=? AND day=?''',
                        (new_day, g.user['id'], current_day))
                get_db().execute('''UPDATE users
                      SET hemisphere=?, theme=?, timezone=?, daily_reset_mode=?, landing_page=?, collection_visibility=?, artwork_preferences=?, track_variations=? WHERE id=?''',
                      (hemi, theme, chosen_timezone or None, reset_mode, landing_page, json.dumps(modes), json.dumps(artwork_prefs), track_variations, g.user['id']))
            flash('Preferences saved.', 'success')
            return redirect(url_for('settings'))
        variation_stats = {cat:variations.totals(variations.progress(get_db(),g.user['id'],cat))
                           for cat in variations.CATEGORIES} if g.user['track_variations'] else {}
        return render_template('settings.html', variation_stats=variation_stats, effective_timezone=user_timezone(),
                               server_timezone=app.config['TIMEZONE'],
                               visibility_modes=visibility_modes(g.user['collection_visibility']), collection_stats=collection_progress(get_db(),g.user['id']),
                               layout_state=layout_state(get_db(), g.user['id']))

    @app.get('/data')
    @requires_login
    def data_page():
        def read_artwork_report(filename):
            if not g.user['is_admin']:
                return None
            try:
                report=json.loads((Path(app.config['DATA_DIR'])/filename).read_text())
                if isinstance(report,dict):
                    report['reported_at']=datetime.fromtimestamp(report['updated_at'],ZoneInfo(user_timezone())).strftime('%Y-%m-%d %I:%M %p %Z')
                    return report
            except (OSError,ValueError,TypeError,KeyError,OverflowError):
                pass
            return None
        return render_template('data.html', catalog_revision=sheet.catalog_version(sheet.BUNDLE), artwork_status=read_artwork_report('artwork-status.json'),
                               artwork_integrity=read_artwork_report('artwork-integrity.json'),
                               auto_artwork=os.environ.get('ACNH_AUTO_ARTWORK','1') == '1')

    @app.get('/data/export')
    @requires_login
    def export_progress():
        rows = get_db().execute('SELECT category, name FROM owned_items WHERE user_id=? ORDER BY category,name',
                                (g.user['id'],)).fetchall()
        collections = {category:[] for category in (*CATEGORIES, 'reward')}
        for row in rows:
            if row['category'] in collections:
                collections[row['category']].append(row['name'])
        generated_at = datetime.now(ZoneInfo(user_timezone()))
        filename = timestamped_filename('acnh-progress', 'json', generated_at)
        changes = [dict(row) for row in get_db().execute('SELECT category,name,changed_at,legacy FROM collection_history WHERE user_id=? ORDER BY category,name', (g.user['id'],))]
        payload = {'version':'2.2','exportDate':generated_at.isoformat(), 'collections':collections, 'collectionHistory':changes, 'variationHistory':variations.export_history(get_db(),g.user['id'])}
        return app.response_class(json.dumps(payload,indent=2,ensure_ascii=False),mimetype='application/json',
            headers={'Content-Disposition':f'attachment; filename="{filename}"'})

    @app.post('/data/import-progress')
    @requires_login
    def import_progress():
        file = request.files.get('file')
        mode = request.form.get('mode')
        if not file or mode not in ('merge','replace'):
            abort(400)
        raw = file.read(8_000_001)
        if len(raw) > 8_000_000:
            flash('Progress file must be under 8 MB.', 'error')
            return redirect(url_for('data_page'))
        try:
            doc = json.loads(raw)
            if not isinstance(doc, dict):
                raise ValueError('Expected a JSON object')
            collections = doc.get('collections')
            if not isinstance(collections,dict): raise ValueError('Expected collections object')
            valid = {}
            indexes = {cat:alias_index(get_db(),cat) for cat in CATEGORIES}
            for category in (*CATEGORIES, 'reward'):
                # Older exports predate these collections; do not erase them.
                if category not in collections: continue
                values = collections.get(category,[])
                if not isinstance(values,list): raise ValueError(f'Invalid {category} collection')
                if len(values) > 10000 or not all(isinstance(x,str) and 0<len(x)<=200 for x in values):
                    raise ValueError(f'Invalid items in {category}')
                if category == 'reward' and any(x not in REWARD_EVENTS for x in values): raise ValueError('Invalid event reward')
                valid[category] = list(dict.fromkeys(resolve(get_db(),category,x,indexes.get(category)) or x for x in values))
            raw_history = doc.get('collectionHistory', [])
            if not isinstance(raw_history,list) or len(raw_history)>60000:
                raise ValueError('Invalid collection history')
            history = {}
            for entry in raw_history:
                if not isinstance(entry,dict): raise ValueError('Invalid history entry')
                cat,name = entry.get('category'),entry.get('name')
                stamp = valid_stamp(entry.get('changed_at'))
                if cat not in (*CATEGORIES, 'reward') or (cat == 'reward' and (not isinstance(name,str) or name not in REWARD_EVENTS)) or not isinstance(name,str) or not 0<len(name)<=200 or stamp is None or entry.get('legacy') not in (0,1):
                    raise ValueError('Invalid history entry')
                name=resolve(get_db(),cat,name,indexes.get(cat)) or name
                previous=history.get((cat,name))
                if previous is None or stamp>previous[0]: history[cat,name] = (stamp, bool(entry['legacy']))
            variant_history = variations.parse_history(doc['variationHistory']) if 'variationHistory' in doc else None
            db = get_db()
            uid = g.user['id']
            incoming = {(cat,name) for cat,names in valid.items() for name in names}
            with db:
                db.execute('BEGIN IMMEDIATE')
                existing = {(r[0],r[1]) for r in db.execute('SELECT category,name FROM owned_items WHERE user_id=?',(uid,))}
                if mode == 'replace':
                    for cat,name in existing-incoming:
                        if cat not in valid: continue
                        set_owned(db,uid,cat,name,False)
                for cat,name in incoming:
                    if (cat,name) not in existing:
                        db.execute('INSERT OR IGNORE INTO owned_items VALUES(?,?,?)',(uid,cat,name))
                        stamp,legacy = history.get((cat,name),(now_ms(),True))
                        write_history(db,uid,cat,name,stamp,legacy)
                    elif mode == 'replace' and (cat,name) in history:
                        write_history(db,uid,cat,name,*history[cat,name])
                # A full progress replacement can restore removal history too.
                if mode == 'replace':
                    for (cat,name),(stamp,legacy) in history.items():
                        if (cat,name) not in incoming:
                            write_history(db,uid,cat,name,stamp,legacy)
                reconcile_reward_history(db,uid)
                variations.import_history(db,uid,variant_history,replace=mode=='replace')
            count = sum(map(len,valid.values()))
            flash(f'{count} collected-item names imported ({mode}).', 'success')
        except (ValueError,TypeError,UnicodeDecodeError) as ex:
            flash(f'Could not import progress: {ex}', 'error')
        return redirect(url_for('data_page'))

    @app.post('/data/restore-complete-backup')
    @requires_login
    def restore_full_backup():
        # A complete restore replaces accounts and all data. Require administrator
        # access and current-password reauthentication, even for a preview.
        if not g.user['is_admin']:
            abort(403)
        if not check_password_hash(g.user['password_hash'], request.form.get('password', '')):
            flash('Current account password is required to review or restore a full backup.', 'error')
            return redirect(url_for('data_page'))
        file = request.files.get('file')
        if not file or not file.filename or not file.filename.lower().endswith('.zip'):
            flash('Select an ACNH Tracker complete-backup ZIP.', 'error')
            return redirect(url_for('data_page'))
        payload = file.read(MAX_ARCHIVE_BYTES + 1)
        mode = request.form.get('mode', 'preview')
        if mode not in ('preview', 'restore'):
            abort(400)
        try:
            plan = inspect_complete_backup(payload)
            c = plan['counts']
            note = (f"{c['users']} user(s), {c['catalog_items']} catalog items, "
                    f"{c['owned_items']} collected checkmarks, {c['daily_tasks']} daily tasks, "
                    f"{c['money_tree_journal']} Money Tree observations and "
                    f"{len(plan['artwork'])} images")
            if mode == 'preview':
                flash('Backup validation passed; no data changed. Contains: ' + note, 'success')
                return redirect(url_for('data_page'))
            if request.form.get('confirm') != 'RESTORE':
                flash('To replace the installation, enter RESTORE exactly.', 'error')
                return redirect(url_for('data_page'))
            if not _restore_lock.acquire(blocking=False):
                abort(409, 'A restoration is already running')
            try:
                # Close this request's connection before SQLite's online backup
                # replaces the live DB. Other requests get a temporary 503.
                close_db()
                # Prepare a new key before touching the DB. Restoring accounts
                # without invalidating the old cookies could grant the wrong user
                # access if user ids changed between installations.
                new_secret = secrets.token_hex(48)
                secret_file = Path(app.config['DATA_DIR']) / '.flask-secret'
                pending = secret_file.with_name('.flask-secret.new')
                pending.write_text(new_secret)
                pending.chmod(0o600)
                try:
                    rollback = apply_complete_backup(plan, app.config['DATABASE'], app.config['DATA_DIR'])
                    # A v0.1.14 backup has no per-user timezone/reset columns.
                    # Upgrade it before allowing any restored account to log in.
                    init_db(app.config['DATABASE'])
                    install_bundled_data(app.config['DATABASE'], app.config['DATA_DIR'])
                    sheet.install(app.config['DATABASE'])
                    villagers.install(app.config['DATABASE'])
                    construction.install(app.config['DATABASE'])
                    special_npcs.install(app.config['DATABASE'])
                    house_exteriors.install(app.config['DATABASE'])
                    materials.install(app.config['DATABASE'])
                    paradise.install(app.config['DATABASE'])
                    supplies.install(app.config['DATABASE'])
                    reconcile_rewards(app.config['DATABASE'])
                    os.replace(pending, secret_file)
                finally:
                    pending.unlink(missing_ok=True)
                app.config['SECRET_KEY'] = new_secret
                app.config['OFFLINE_NAMESPACE'] = hashlib.sha256(new_secret.encode()).hexdigest()[:18]
                session.clear()
                flash('Full backup restored: ' + note + '. Sign in with an account from the backup. '
                      'A safety copy of the previous database is in backups/pre-restore.sqlite3.', 'success')
                app.logger.warning('Full backup restoration completed; previous database retained at %s', rollback)
                return redirect(url_for('login'))
            finally:
                _restore_lock.release()
        except (ValueError, OSError, sqlite3.DatabaseError) as exc:
            app.logger.warning('Backup restoration was rejected or failed: %s', exc)
            flash('Backup not restored: ' + str(exc), 'error')
            return redirect(url_for('data_page'))

    @app.get('/data/complete-backup')
    @requires_login
    def complete_backup():
        if not g.user['is_admin']:
            abort(403)
        database = Path(app.config['DATA_DIR']) / 'backups' / 'tracker.sqlite3'
        make_backup(app.config['DATABASE'], str(database))
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
            archive.write(database, 'tracker.sqlite3')
            root = Path(app.config['DATA_DIR'])/'artwork'
            included = set()
            if root.exists():
                for file in root.rglob('*'):
                    if (file.is_file() and file.suffix in ('.png','.webp')
                            and file.resolve().is_relative_to(root.resolve())):
                        relative = file.relative_to(root).as_posix()
                        effective = active_path(root.parent, original_id(relative), file) or file
                        archive.write(effective, 'artwork/'+relative)
                        included.add(relative)
            # Fresh slim installations may have original artwork only in the
            # managed object store, not the legacy artwork directory.
            for desc in local_manifest(BUNDLE_DIR)['archives'].values():
                for asset, row in desc['assets'].items():
                    relative = row.get('legacy')
                    if not relative or relative in included:
                        continue
                    effective = active_path(root.parent, asset, root/relative)
                    if effective is not None:
                        archive.write(effective, 'artwork/'+relative)
                        included.add(relative)
            archive.writestr('RESTORE.txt',
                'Private backup: contains user account hashes, collection progress, and artwork.\n'
                'To restore, stop the container, restore tracker.sqlite3 under /data and\n'
                'artwork/ under /data/artwork, then restart the app. Preserve passwords.\n')
        memory.seek(0)
        return send_file(memory,as_attachment=True,download_name=download_name('acnh-tracker-complete-backup', 'zip'),
                         mimetype='application/zip')

    @app.get('/artwork/<category>/<path:name>')
    @requires_login
    def item_artwork(category, name):
        if category not in CATEGORIES:
            abort(404)
        name=resolve(get_db(),category,name)
        if name is None: abort(404)
        row = get_db().execute('SELECT path FROM catalog_images WHERE category=? AND name=?',
                               (category, name)).fetchone()
        asset=image_asset(category,name,original=bool(row))
        if asset:
            return send_file(sheet.asset_path(app.config['DATA_DIR'],asset),mimetype='image/png',conditional=True,max_age=0)
        if row is None:
            abort(404)
        root = Path(app.config['DATA_DIR']) / 'artwork'
        path = root / row['path']
        if not path.resolve().is_relative_to(root.resolve()):
            abort(404)
        path = active_path(root.parent, original_id(row['path']), path) or path
        if not path.is_file():
            abort(404)
        return send_file(path, mimetype='image/webp' if path.suffix == '.webp' else 'image/png',
                         conditional=True, max_age=0)

    @app.get('/spreadsheet-artwork/<asset>')
    @requires_login
    def spreadsheet_artwork(asset):
        path=sheet.asset_path(app.config['DATA_DIR'],asset)
        if path is None: abort(404)
        return send_file(path,mimetype='image/png',conditional=True,max_age=86400)

    @app.get('/data/database-backup')
    @requires_login
    def manual_backup():
        if not g.user['is_admin']:
            abort(403)
        path = str(Path(app.config['DATA_DIR'])/'backups'/'tracker.sqlite3')
        make_backup(app.config['DATABASE'],path)
        return send_file(path,as_attachment=True,download_name=download_name('acnh-tracker-backup', 'sqlite3'),mimetype='application/octet-stream')

    return app
