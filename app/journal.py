"""Small account-owned journal features. All writes use caller's transaction."""
from datetime import date, timedelta
import json
from .catalog import CATEGORIES
from .encoded_catalog import CatalogReader
from .events import INFO, recipe_matches, catalog_event_matches, ZODIAC_ANIMALS
from .collection_history import state, history_label, write_history, now_ms

SCHEMA = '''
CREATE TABLE IF NOT EXISTS milestones (
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 scope TEXT NOT NULL, threshold INTEGER NOT NULL,
 PRIMARY KEY(user_id,scope,threshold));
CREATE TABLE IF NOT EXISTS golden_progress (
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 tool TEXT NOT NULL, progress INTEGER NOT NULL,
 PRIMARY KEY(user_id,tool));
CREATE TABLE IF NOT EXISTS turnip_weeks (
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 week TEXT NOT NULL, buy INTEGER, quantity INTEGER, prices TEXT NOT NULL,
 previous_pattern INTEGER, first_buy INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(user_id,week));
'''
GOLDEN = {
 'Golden rod': ('Complete the fish Critterpedia',80,'fish'),
 'Golden net': ('Complete the insect Critterpedia',80,'bugs'),
 'Golden axe': ('Break 100 axes',100,None),
 'Golden shovel': ('Help Gulliver (not Gullivarrr) 30 times',30,None),
 'Golden slingshot': ('Pop 300 balloons, then shoot the golden balloon',300,None),
 'Golden watering can': ('Reach a five-star island rating',5,None),
}

# One entry per item, not per color variation. The same name across events
# shares its checkmark. These are tracked separately from the museum totals.
REWARD_GROUPS = {
 'nanakusa':'Nanakusa gayu', 'big-game':'Football rug|Fiery cheer megaphone|Football cheer megaphone|Glittery cheer megaphone|Starry cheer megaphone',
 'setsubun-shop':'Bean-tossing kit','groundhog':'Resetti model', 'valentine-shop':'Chocolate heart|Heart-shaped bouquet',
 'hinamatsuri':'Hinaningyo|Blossom lantern','pi':'π pie','shamrock-shop':'Shamrock doorplate|Shamrock rug|Shamrock soda',
 'fools':'Whoopee cushion','singmogil':'Forsythia','prom':'Prom sash|Prom wall|Prom flooring','nature':'Cool globe',
 'children':'Carp banner|Newsprint helmet','mothers':'Thank-you Mom mug|Carnations','international-children':'Handmade cape|Handmade crown',
 'wedding-shop':'Nuptial bell|Nuptial doorplate|Nuptial ring pillow|Flower-petal basket','fathers':'Thank-you Dad mug|Thank-you Dad apron',
 'tanabata':'Bamboo grass','bastille':'Phrygian cap','cowboy':'Rodeo-style springy ride-on','obon':'Cucumber horse|Eggplant cow',
 'tomato':'Tomato Festival tee','grape':'Grape-harvest basket','dead':'Marigold decoration','lantern':'Handheld lantern','shichi':'Chitose ame',
 'omisoka':"New Year's noodles",'silvester':'Berliner','nochevieja':'Twelve-grape dish','nye-shop':'Olivier salad|Sparkling cider',
 'shogatsu':"Kadomatsu|Kagamimochi|New Year's shimekazari|Osechi|Otoshidama envelope",'new-year-shop':'2021 celebratory arch|2022 celebratory arch|Yut Nori|'+'|'.join(f'Zodiac {animal} figurine' for animal in ('rat','ox','tiger','rabbit','dragon','snake','horse','sheep','monkey','rooster','dog','pig','boar')),
 'summer-solstice':'Sunflower crown|Sunflower rug|Sunflower sunglasses|Maypole','winter-solstice':'Midwinter sweater|Aurora wall|Bathtub with yuzu|Tangyuan',
 'cheese':'Double Gloucester cheese','marine':'Ship-wheel door decoration','venice':'Venetian carnival mask',
 'lunar-shop':'Lunar New Year decoration|Lucky red envelope','seollal':'Bokjumeoni lucky pouch','dano':'Surichwi tteok','dragon-boat':'Festival zongzi',
 'cowherd':'Orihime outfit|Hikoboshi outfit','moon':'Moon rug|Dango|Moon cakes','chuseok':'Songpyeon',
 'toy-day':"Toy Day stockings|Toy Day sleigh|Jingle's photo","halloween":"Spooky wall|Spooky flooring|Spooky rug|Jack's face|Jack's robe",
 'museum':'Fish plaque|Bug plaque|Fossil plaque|Art plaque','may-day':"Rover's briefcase|Rover's photo",
 'fishing':'Fish print|Fish rug|Fish pochette|Fish-print tee|Fish doorplate|Fish-drying rack|Fish wand|Fishing-rod stand|Fresh cooler|Marine pop wall|Anchor statue|Fish umbrella|Tackle bag|Bronze fish trophy|Silver fish trophy|Gold fish trophy',
 'bug-off':'Artisanal bug cage|Bug cage|Bug aloha shirt|Bug wand|Butterflies wall|Butterfly backpack|Ladybug rug|Ladybug umbrella|Spider doorplate|Spider web|Termite mound|Toy centipede|Toy cockroach|Bronze bug trophy|Silver bug trophy|Gold bug trophy',
 'festivale':'Festivale balloon lamp|Festivale confetti machine|Festivale drum|Festivale flag|Festivale float|Festivale garland|Festivale lamp|Festivale parasol|Festivale stage|Festivale stall',
 'turkey':'Turkey Day rug|Turkey Day wall|Turkey Day flooring|Cornucopia',
 'fireworks':'Star bopper|Heart bopper|Flower bopper|Bulb bopper',
 'wedding':"Wedding bench|Wedding table|Wedding chair|Wedding flower stand|Wedding decoration|Wedding head table|Wedding pipe organ|Wedding arch|Wedding cake|Wedding candle set|Wedding welcome board|Wedding dress|Wedding tuxedo|Bridal veil|Wedding pumps|Wedding shoes|Wedding-party wall|White wedding wall|Brown wedding wall|Green wedding wall|White wedding flooring|Brown wedding flooring|Green wedding flooring|White wedding rug|Red wedding rug|Blue wedding rug|Reese & Cyrus photo plate",
 'bunny':'Bunny Day basket|Bunny Day candy|Bunny Day garden flag|Bunny Day planter box|Bunny Day topiary|Bunny Day tree',
}
REWARD_GROUPS = {key: tuple(names.split('|')) for key,names in REWARD_GROUPS.items()}
# Existing reward keys stay valid for saved progress and older exports.
LEGACY_REWARD_NAMES = frozenset(name for names in REWARD_GROUPS.values() for name in names)
FIREWORKS_RAFFLE = (
    'Red sparkler', 'Blue sparkler', 'Fountain firework', 'Bubble blower',
    'Uchiwa fan', 'Pinwheel', 'Tweeter', 'Blue balloon', 'Red balloon',
    'Yellow balloon', 'Green balloon', 'Pink balloon', 'Ramune-soda frozen treat',
    'Orange frozen treat', 'Chocolate frozen treat', 'Plain cotton candy',
    'Melon cotton candy', 'Ramune-soda cotton candy', 'Strawberry cotton candy',
    'Boba milk tea', 'Boba coffee', 'Boba strawberry tea', 'Boba mango tea', 'Boba green tea',
)
REWARD_GROUPS['fireworks'] += FIREWORKS_RAFFLE
REWARD_GROUPS.update({
    'countdown': ('Light stick', 'Party popper', "New Year's hat", "New Year's silk hat"),
    'toy-prep': ('Dinosaur toy', 'Dollhouse', "Kids' tent", 'Mini circuit',
                 'Pop-up book', 'Puppy plushie', 'RC helicopter', 'Tin robot'),
    'setsubun': ('Horned-ogre mask', 'Ogre costume', 'Okame mask'),
    'shamrock': ('Shamrock hat', 'Shamrock shoes', 'Shamrock suit', 'Shamrock sunglasses'),
    'valentine': REWARD_GROUPS['valentine-shop'],
    'festivale-prep': tuple(name for name in REWARD_GROUPS['festivale'] if name != 'Festivale float'),
})

# Historical and zodiac offers have their own date-specific event cards.
# Keep old reward names recognized for migration/import through REWARD_EVENTS.
REWARD_GROUPS['new-year-shop'] = ('Yut Nori',)
for year in (2021,2022):
    REWARD_GROUPS['new-year-'+str(year)] = (f'{year} celebratory arch',)
for animal in ZODIAC_ANIMALS:
    key = 'zodiac-shop-'+animal.lower()
    REWARD_GROUPS[key] = (f'Zodiac {animal.lower()} figurine',)
    if animal=='Pig':
        REWARD_GROUPS[key] += ('Zodiac boar figurine',)

REWARD_EVENTS = {}
for key,names in REWARD_GROUPS.items():
    for name in names:
        REWARD_EVENTS.setdefault(name, []).append(key)


# Preserve the existing recipe preference for previously linked event rewards.
# Never conflate two distinct non-recipe items with the same name.
REWARD_CATALOG_CATEGORIES = ('furniture','clothing','goods','photos','posters',
                             'wallpaper','flooring','rugs','fencing','cards',
                             'reactions','music','gyroid','diy')
RETIRED_HALLOWEEN = ('Spooky wall','Spooky flooring','Spooky rug')


def reward_identity(db, name):
    """Resolve exact, unambiguous existing catalog names; never invent keys."""
    placeholders = ','.join('?' for _ in REWARD_CATALOG_CATEGORIES)
    matches = [tuple(row) for row in db.execute(
        f"""SELECT category,name FROM catalog_items
            WHERE category IN ({placeholders}) AND name=? COLLATE NOCASE""",
        (*REWARD_CATALOG_CATEGORIES,name))]
    # Recipe identity was already used for legacy rewards. Keep it stable.
    if name in LEGACY_REWARD_NAMES:
        recipes = [row for row in matches if row[0]=='diy']
        if len(recipes)==1:
            return recipes[0]
    return matches[0] if len(matches)==1 else ('reward',name)


def reconcile_reward_history(db, uid=None):
    """Move duplicate checkmarks after catalog installation; caller owns transaction.

    Keep original states in an archive. The latest explicit change wins over
    an undated legacy value; for equally reliable ties keep the catalog state.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS reward_history_archive (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        source_category TEXT NOT NULL, source_name TEXT NOT NULL,
        target_category TEXT NOT NULL, target_name TEXT NOT NULL,
        owned INTEGER NOT NULL, changed_at INTEGER NOT NULL, legacy INTEGER NOT NULL,
        PRIMARY KEY(user_id,source_category,source_name,target_category,target_name,
                    owned,changed_at,legacy))""")
    params = () if uid is None else (uid,)
    user_filter = '' if uid is None else ' AND user_id=?'
    aliases = db.execute("""SELECT user_id,category,name FROM collection_history
        WHERE (category='reward' OR (category='diy' AND name IN
              ('Spooky wall','Spooky flooring','Spooky rug')))""" + user_filter, params).fetchall()
    moved = 0
    def rank(value):
        return (not value['legacy'], value['changed_at'] or 0)
    def archive(user,source,target,value):
        if value['changed_at'] is None:
            return
        db.execute('INSERT OR IGNORE INTO reward_history_archive VALUES(?,?,?,?,?,?,?,?)',
                   (user,*source,*target,int(value['owned']),value['changed_at'],int(value['legacy'])))
    for user, category, name in aliases:
        if name not in REWARD_EVENTS:
            continue
        if category=='diy' and db.execute(
            "SELECT 1 FROM catalog_items WHERE category='diy' AND name=?",(name,)).fetchone():
            continue
        source = (category,name)
        target = reward_identity(db,name)
        if target == source or target[0]=='reward':
            continue
        original = state(db,user,*source)
        current = state(db,user,*target)
        archive(user,source,target,original)
        archive(user,target,target,current)
        if current['changed_at'] is None or rank(original)>rank(current):
            if original['owned']:
                db.execute('INSERT OR IGNORE INTO owned_items VALUES(?,?,?)',(user,*target))
            else:
                db.execute('DELETE FROM owned_items WHERE user_id=? AND category=? AND name=?',(user,*target))
            write_history(db,user,*target,original['changed_at'],original['legacy'])
        db.execute('DELETE FROM owned_items WHERE user_id=? AND category=? AND name=?',(user,*source))
        db.execute('DELETE FROM collection_history WHERE user_id=? AND category=? AND name=?',(user,*source))
        moved += 1
    return moved


def reward_source(key, name):
    if name.startswith(('2021 celebratory','2022 celebratory')):
        return 'Historical year-specific Nook Shopping item; check trading or time travel availability.'
    if name.startswith('Zodiac '): return 'Nook Shopping in the corresponding zodiac year; also possible from Katrina.'
    if key == 'toy-day':
        return {'Toy Day stockings':'Give Jingle three festive wrapping papers.', 'Toy Day sleigh':'Deliver all presents to villagers for Jingle.', "Jingle's photo":'Interact with the stockings after Toy Day.'}[name]
    if INFO[key]['group']=='shopping': return 'Nook Shopping during the seasonal offer.'
    if key=='turkey': return 'Complete Franklin’s four holiday dishes.'
    if key=='museum': return 'Complete the corresponding museum stamp rally.'
    if key in ('fishing','bug-off'): return 'Redeem event points; trophies are awarded at lifetime event-point milestones.'
    if key=='wedding': return 'Wedding photo sessions and heart-crystal exchanges on Harv’s Island.'
    if key == 'fireworks':
        if name in FIREWORKS_RAFFLE:
            return 'Enter Redd’s raffle during the fireworks show (500 Bells per ticket).'
        return 'Speak to Isabelle during the fireworks show.'
    if key == 'countdown':
        if name == 'Light stick':
            return 'Speak to Isabelle at the plaza on December 31.'
        if name == 'Party popper':
            return 'Speak to Tom Nook at the plaza for five party poppers.'
        return 'Buy from Tom Nook at the plaza. The hat style varies by island and year.'
    if key == 'toy-prep':
        return 'Check the seasonal display at the upgraded Nook’s Cranny.'
    if key in ('setsubun', 'shamrock'):
        return 'Check Able Sisters during the event.'
    if key == 'valentine':
        return 'Check your mail for gifts from Isabelle and villagers with high friendship.'
    if key == 'festivale-prep':
        return 'Check the seasonal display at Nook’s Cranny before Festivale.'
    return INFO[key]['description']


def initialize_reward_history(db):
    # Preserve the three old non-craftable Halloween items as rewards without
    # deleting the historical DIY rows. An existing reward history wins.
    for name in ('Spooky wall','Spooky flooring','Spooky rug'):
        for uid,stamp,legacy in db.execute("""SELECT o.user_id,h.changed_at,h.legacy FROM owned_items o
                LEFT JOIN collection_history h USING(user_id,category,name)
                WHERE o.category='diy' AND o.name=?""",(name,)).fetchall():
            if state(db,uid,'reward',name)['changed_at'] is not None: continue
            db.execute('INSERT OR IGNORE INTO owned_items VALUES(?,?,?)',(uid,'reward',name))
            write_history(db,uid,'reward',name,stamp or now_ms(),bool(legacy) if stamp else True)


def reward_rows(db, uid, key, zone):
    rows=[]
    for name in REWARD_GROUPS.get(key, ()):
        cat,canonical=reward_identity(db,name)
        item=state(db,uid,cat,canonical)
        rows.append(dict(item, name=canonical, category=cat, label=history_label(item,zone),
            source=reward_source(key,name),
            image=bool(db.execute('SELECT 1 FROM catalog_images WHERE category=? AND name=?',(cat,canonical)).fetchone())))
    return rows


def catalog_event_rows(db, uid, key, zone, excluded=()):
    """Existing catalog checkmarks only. Never create reward keys from tags."""
    excluded = {name.casefold() for name in excluded}
    rows = []
    # SQLite filters to records with a populated source field before decoding.
    reader=CatalogReader(db)
    source=db.execute(f"""SELECT c.*{reader.fields}
            FROM catalog_items c{reader.join} WHERE c.category!='diy'
              AND CASE WHEN typeof(c.metadata)='blob' THEN 1
                       ELSE json_type(c.metadata,'$.workbook_fields."Season/Event"')='array' END
            ORDER BY c.category,c.name""")
    for row in reader.rows(source):
        category,name=row['category'],row['name']
        if category not in CATEGORIES or name.casefold() in excluded:
            continue
        if not catalog_event_matches(reader.metadata(row),key):
            continue
        item = state(db,uid,category,name)
        rows.append(dict(item,name=name,category=category,label=history_label(item,zone),
                         source='Spreadsheet seasonal association (not necessarily an event prize)',
                         image=bool(db.execute('SELECT 1 FROM catalog_images WHERE category=? AND name=?',
                                               (category,name)).fetchone())))
    return rows


def milestone_groups(db, uid, category, name):
    if category not in CATEGORIES: return {}
    total,owned=db.execute("""SELECT COUNT(*),COUNT(o.name) FROM catalog_items c
        LEFT JOIN owned_items o ON o.user_id=? AND o.category=c.category AND o.name=c.name
        WHERE c.category=?""",(uid,category)).fetchone()
    groups={category:(CATEGORIES[category],total,owned)}
    if category=='diy':
        reader=CatalogReader(db)
        source=db.execute(f"SELECT c.*{reader.fields} FROM catalog_items c{reader.join} WHERE c.category='diy' AND c.name=?",(name,))
        item=next(reader.rows(source),None)
        match=reader.metadata(item) if item else {}
        tokens={e['recipe'] for e in INFO.values() if e['recipe'] and recipe_matches(match,e['recipe'])}
        if tokens:
            source=db.execute(f"""SELECT c.*,o.name IS NOT NULL AS owned{reader.fields} FROM catalog_items c
                LEFT JOIN owned_items o ON o.user_id=? AND o.category=c.category AND o.name=c.name
                {reader.join} WHERE c.category='diy'""",(uid,))
            rows=[(reader.metadata(row),row['owned']) for row in reader.rows(source)]
            for token in tokens:
                chosen=[owned for meta,owned in rows if recipe_matches(meta,token)]
                groups['recipe:'+token]=(token,len(chosen),sum(chosen))
    return groups


def record_milestones(db, uid, groups, notify=False):
    messages=[]
    for scope,(label,total,owned) in groups.items():
        if not total: continue
        reached=[]
        for threshold in (25,50,75,100):
            if owned*100>=total*threshold:
                result=db.execute('INSERT OR IGNORE INTO milestones VALUES(?,?,?)',(uid,scope,threshold))
                if result.rowcount and notify: reached.append(threshold)
        if reached: messages.append(f'{label}: {max(reached)}% milestone reached! ({owned}/{total})')
    return messages


def golden_rows(db, uid):
    manual=dict(db.execute('SELECT tool,progress FROM golden_progress WHERE user_id=?',(uid,)))
    result=[]
    for name,(label,total,category) in GOLDEN.items():
        count=(db.execute('SELECT COUNT(*) FROM owned_items o JOIN catalog_items c USING(category,name) WHERE o.user_id=? AND c.category=?',(uid,category)).fetchone()[0] if category else manual.get(name,0))
        learned=state(db,uid,'diy',name)['owned']
        result.append(dict(name=name,label=label,total=total,progress=min(total,count),manual=category is None,learned=learned))
    return result


def sunday(day):
    return day-timedelta(days=(day.weekday()+1)%7)


def parse_week(value, today):
    if not value: return sunday(today)
    d=date.fromisoformat(value)
    if d.weekday()!=6 or d.year<2000 or d.year>2100: raise ValueError('Select a Sunday between 2000 and 2100.')
    return d


def parse_turnips(form):
    def number(key,low,high):
        raw=form.get(key,'').strip()
        if not raw: return None
        if not raw.isascii() or not raw.isdecimal() or len(raw)>9: raise ValueError('Use whole numbers for turnip prices and quantity.')
        value=int(raw)
        if not low<=value<=high: raise ValueError(f'{key}: enter a value from {low} to {high}.')
        return value
    return number('buy',90,110),number('quantity',0,999999),[number(f'price{i}',9,660) for i in range(12)]

