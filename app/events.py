"""Offline ACNH event calendar. Dates are local island calendar dates, inclusive.

References and supported lunar years are documented in EVENT_CALENDAR.md.
No network requests or database changes are needed for the calendar.
"""
from calendar import monthrange
from datetime import date, timedelta

DAY = timedelta(days=1)
GROUPS = {'island': 'Island events', 'season': 'Seasonal crafting', 'shopping': 'Nook Shopping'}
# Lunar holiday dates: ACNH Data Spreadsheet, Seasons and Events worksheet.
# Verified modern-year values 2026–2060; not historical availability.
# Each tuple: Lunar New Year, Dragon Boat, Qixi, Mid-Autumn (month, day).
LUNAR = {
    2026: ((2,17),(6,19),(8,19),(9,25)),
    2027: ((2,6),(6,9),(8,8),(9,15)),
    2028: ((1,26),(5,28),(8,26),(10,3)),
    2029: ((2,13),(6,16),(8,16),(9,22)),
    2030: ((2,3),(6,5),(8,5),(9,12)),
    2031: ((1,23),(6,24),(8,24),(10,1)),
    2032: ((2,11),(6,12),(8,12),(9,19)),
    2033: ((1,31),(6,1),(8,1),(9,8)),
    2034: ((2,19),(6,20),(8,20),(9,27)),
    2035: ((2,8),(6,10),(8,10),(9,16)),
    2036: ((1,28),(5,30),(8,28),(10,4)),
    2037: ((2,15),(6,18),(8,17),(9,24)),
    2038: ((2,4),(6,7),(8,7),(9,13)),
    2039: ((1,24),(5,27),(8,26),(10,2)),
    2040: ((2,12),(6,14),(8,14),(9,21)),
    2041: ((2,1),(6,3),(8,3),(9,10)),
    2042: ((1,22),(6,22),(8,22),(9,28)),
    2043: ((2,10),(6,11),(8,11),(9,17)),
    2044: ((1,30),(5,31),(7,31),(10,5)),
    2045: ((2,17),(6,19),(8,19),(9,25)),
    2046: ((2,6),(6,9),(8,8),(9,15)),
    2047: ((1,26),(5,29),(8,27),(10,4)),
    2048: ((2,14),(6,15),(8,16),(9,22)),
    2049: ((2,2),(6,4),(8,5),(9,11)),
    2050: ((1,23),(6,23),(8,23),(9,30)),
    2051: ((2,11),(6,13),(8,13),(9,19)),
    2052: ((2,1),(6,1),(8,1),(9,7)),
    2053: ((2,19),(6,20),(8,20),(9,26)),
    2054: ((2,8),(6,10),(8,10),(9,16)),
    2055: ((1,28),(5,30),(8,29),(10,5)),
    2056: ((2,15),(6,17),(8,17),(9,24)),
    2057: ((2,4),(6,6),(8,6),(9,13)),
    2058: ((1,24),(6,25),(8,25),(10,2)),
    2059: ((2,12),(6,14),(8,14),(9,21)),
    2060: ((2,2),(6,3),(8,2),(9,9)),
}


def easter(y):
    """Gregorian computus (Meeus/Jones/Butcher)."""
    a=y%19; b,c=divmod(y,100); d,e=divmod(b,4)
    f=(b+8)//25; g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30; i,k=divmod(c,4)
    l=(32+2*e+2*i-h-k)%7; m=(a+11*h+22*l)//451
    n=h+l-7*m+114
    return date(y,n//31,n%31+1)


def nth(y,m,weekday,n):
    first=date(y,m,1)
    return first+DAY*((weekday-first.weekday())%7+7*(n-1))


def last(y,m,weekday):
    end=date(y,m,monthrange(y,m)[1])
    return end-DAY*((end.weekday()-weekday)%7)


# Event metadata: one authoritative key shared by calendar and recipe pages.
# Recipe tokens match the bundled source dataset's season_event field exactly.
INFO = {}
def define(key,title,group,icon,description,recipe=None,hours=None):
    INFO[key]=dict(key=key,title=title,group=group,icon=icon,description=description,recipe=recipe,hours=hours)

for args in [
 ('new-year','New Year’s Day','island','🎊','Welcome the new year on your island.'),
 ('fishing','Fishing Tourney','island','🎣','Catch fish for C.J. and redeem points for fishing rewards.',None,'9 AM – 6 PM; redeem points until 8 PM'),
 ('bug-off','Bug-Off','island','🦋','Catch insects for Flick and redeem points for bug rewards.',None,'9 AM – 6 PM; redeem points until 8 PM'),
 ('setsubun','Setsubun','island','👹','Look for themed clothing at Able Sisters.'),
 ('valentine','Valentine’s Day','island','💝','Check your mailbox for gifts from Isabelle and close villagers.'),
 ('festivale-prep','Festivale preparations','island','🪩','Shop for Festivale furniture and clothing before the celebration.'),
 ('festivale','Festivale','island','🦚','Collect feathers and trade with Pavé for Festivale rewards.','Festivale'),
 ('shamrock','Shamrock Day','island','☘️','Find themed clothes and balloon recipes.','Shamrock Day'),
 ('bunny-prep','Bunny Day preparations','island','🥚','Gather eggs, learn recipes and shop for seasonal items.','Bunny Day'),
 ('bunny','Bunny Day','island','🐇','Meet Zipper and finish egg-themed crafting challenges.','Bunny Day'),
 ('may-day','May Day','island','🧩','Use your airport ticket to visit Rover’s maze and earn rewards.'),
 ('museum','International Museum Day','island','🏛️','Visit the museum for the stamp rally and plaques.'),
 ('wedding','Wedding Season','island','💒','Photograph Reese and Cyrus on Harv’s Island; trade heart crystals.','Wedding Season'),
 ('fireworks','Fireworks Show','island','🎆','Enjoy fireworks, collect a bopper and enter Redd’s raffle.',None,'7 PM – midnight'),
 ('halloween-prep','Halloween preparations','island','🍬','Buy candy, grow pumpkins and collect Spooky recipes.','Halloween'),
 ('halloween','Halloween','island','🎃','Trade candy and lollipops with Jack and villagers.','Halloween','5 PM – midnight'),
 ('turkey','Turkey Day','island','🦃','Bring Franklin ingredients for the holiday feast.','Turkey Day','9 AM – midnight'),
 ('turkey-after','Turkey Day recipe sale','island','🍲','Look for Cozy Turkey Day DIYs and items at Nook’s Cranny.','Turkey Day'),
 ('nook-friday','Nook Friday','island','🏷️','Check Nook’s Cranny for its seasonal 30% sale.'),
 ('toy-prep','Toy Day toy sale','island','🧸','Check the seasonal toy display at the upgraded Nook’s Cranny.'),
 ('toy-day','Toy Day','island','🎁','Help Jingle deliver presents to villagers.','Toy Day'),
 ('countdown','New Year’s Eve Countdown','island','⏰','Meet at the plaza for the countdown and midnight fireworks.',None,'11 PM – 2 AM next day (countdown festivities)'),
 ('lunar-day','Lunar New Year','island','🏮','Lunar New Year island celebration.',None,'5 AM – 5 AM next day'),
 ('bamboo','Young spring bamboo','season','🎋','Hit bamboo with an axe and collect seasonal recipes.','young spring bamboo'),
 ('cherry','Cherry-blossom season','season','🌸','Catch petals and learn cherry-blossom recipes.','cherry-blossom petals'),
 ('shells','Summer shell season','season','🐚','Pick up blue summer shells and learn seasonal recipes.','summer shells'),
 ('acorns','Acorn and pine cone season','season','🌰','Shake hardwood and cedar trees for seasonal materials.','acorns and pine cones'),
 ('mushrooms','Mushroom season','season','🍄','Gather mushrooms near trees and collect mushroom recipes.','mushrooms'),
 ('maple','Maple leaf season','season','🍁','Catch falling maple leaves with a net.','maple leaves'),
 ('snow','Snowflake and Snowboy season','season','❄️','Catch snowflakes and build Snowboys for frozen recipes.','snowflakes'),
 ('ornaments','Festive ornament season','season','🎄','Shake decorated cedar trees to gather ornaments.','ornaments'),
]: define(*args)

# Fixed shopping windows. These are global offers, not the player's region.
# The last day is inclusive. A year-crossing window is anchored at its start.
SHOP = [
 ('nanakusa','Nanakusa Gayu',(1,5),(1,7),'Nanakusa gayu'),
 ('big-game','Big Game Celebration',(1,15),(2,15),'Football-themed items'),
 ('setsubun-shop','Setsubun',(1,25),(2,3),'Bean-tossing kit'),
 ('groundhog','Groundhog Day',(1,25),(2,2),'Resetti model'),
 ('valentine-shop','Valentine’s Day',(2,1),(2,14),'Chocolate heart and heart-shaped bouquet'),
 ('hinamatsuri','Hinamatsuri',(2,22),(3,3),'Hinaningyo and blossom lantern'),
 ('pi','Pi Day',(3,1),(3,14),'π pie'),
 ('shamrock-shop','Shamrock Day',(3,10),(3,17),'Shamrock-themed items'),
 ('fools','April Fools’ Day',(3,26),(4,1),'Whoopee cushion'),
 ('singmogil','Singmogil',(4,1),(4,10),'Forsythia'),
 ('prom','Prom',(4,1),(4,30),'Prom-themed items'),
 ('nature','Nature Day',(4,15),(4,22),'Cool globe. The 2020 Nook Miles activity was removed in version 1.9.0.'),
 ('children','Children’s Day',(4,26),(5,5),'Carp banner and newsprint helmet'),
 ('mothers','Mother’s Day',(5,1),(5,31),'Thank-you Mom mug and carnations'),
 ('international-children','International Children’s Day',(6,1),(6,15),'Handmade cape and crown'),
 ('wedding-shop','Wedding Season',(6,1),(6,30),'Wedding-themed items'),
 ('fathers','Father’s Day',(6,1),(6,30),'Thank-you Dad mug and apron'),
 ('tanabata','Tanabata',(7,1),(7,7),'Bamboo grass'),
 ('bastille','Le 14 juillet',(7,10),(7,20),'Phrygian cap'),
 ('cowboy','Cowboy Festival',(7,15),(8,15),'Rodeo-style springy ride-on'),
 ('obon','Obon',(8,10),(8,16),'Cucumber horse and eggplant cow'),
 ('tomato','Tomato Festival',(8,20),(8,31),'Tomato festival tee'),
 ('grape','Grape Harvest Festival',(9,1),(9,30),'Grape-harvest basket'),
 ('dead','Day of the Dead',(10,25),(11,3),'Marigold decoration'),
 ('lantern','Lantern Festival',(11,1),(11,11),'Handheld lantern'),
 ('shichi','Shichi-Go-San',(11,11),(11,20),'Chitose ame'),
 ('omisoka','Ōmisoka',(12,22),(12,31),'New Year’s noodles'),
 ('silvester','Silvester',(12,22),(12,31),'Berliner'),
 ('nochevieja','Nochevieja',(12,22),(12,31),'Twelve-grape dish'),
 ('nye-shop','New Year’s Eve',(12,22),(12,31),'Olivier salad and sparkling cider'),
 ('shogatsu','Shōgatsu',(12,22),(1,5),'Japanese New Year decorations and food'),
 ('new-year-shop','New Year’s Day',(12,22),(1,5),'New Year items, including the year-specific zodiac figurine'),
]
for key,title,_,_,desc in SHOP: define(key,title,'shopping','🛍️',desc)
for key,title,desc in [
 ('summer-solstice','Summer Solstice','Sunflower-themed items and maypole'),
 ('winter-solstice','Winter Solstice','Midwinter sweater, aurora wall, bathtub with yuzu and tangyuan'),
 ('cheese','Cheese Rolling','Double Gloucester cheese'),
 ('marine','Marine Day','Marine Day merchandise'),
 ('venice','Carnival of Venice','Venetian carnival mask'),
 ('lunar-shop','Lunar New Year','Lunar New Year decoration and lucky red envelope'),
 ('seollal','Seollal','Bokjumeoni lucky pouch'),
 ('dano','Dano Festival','Surichwi tteok'),
 ('dragon-boat','Dragon Boat Festival','Festival zongzi'),
 ('cowherd','Cowherd & Weaver Girl Day','Orihime and Hikoboshi outfits'),
 ('moon','Moon-Viewing Day','Moon rug, dango and moon cakes'),
 ('chuseok','Chuseok','Songpyeon'),
]: define(key,title,'shopping','🛍️',desc)


def occurrences(y,hemi):
    rows=[]
    def add(key,start,end=None):
        rows.append(dict(INFO[key],start=start,end=end or start))
    def fixed(key,start,end=None):
        a=date(y,*start); end=end or start
        b=date(y+int(end<start),*end)
        add(key,a,b)
    e=easter(y); fest=e-48*DAY; turkey=nth(y,11,3,4)
    for key,start,end in [
        ('new-year',(1,1),None),('setsubun',(2,1),(2,3)),('valentine',(2,14),None),
        ('shamrock',(3,10),(3,17)),('may-day',(4,29),(5,7)),('museum',(5,18),(5,31)),
        ('wedding',(6,1),(6,30)),('halloween-prep',(10,1),(10,30)),('halloween',(10,31),None),
        ('toy-prep',(12,1),(12,25)),('toy-day',(12,24),None),('countdown',(12,31),None),
        ('ornaments',(12,15),(1,6)),
    ]: fixed(key,start,end)
    if date(y,2,1)<fest: add('festivale-prep',date(y,2,1),fest-DAY)
    add('festivale',fest); add('bunny-prep',e-7*DAY,e-DAY); add('bunny',e)
    for m in (1,4,7,10): add('fishing',nth(y,m,5,2))
    for m in ((6,7,8,9) if hemi=='north' else (1,2,11,12)): add('bug-off',nth(y,m,5,4 if hemi=='north' else 3))
    for d in range(1,32):
        if date(y,8,d).weekday()==6: add('fireworks',date(y,8,d))
    add('turkey',turkey); add('turkey-after',turkey+DAY,date(y,11,30)); add('nook-friday',nth(y,11,4,4),date(y,11,30))
    if hemi=='north':
        for key,start,end in [('bamboo',(2,25),(5,31)),('cherry',(4,1),(4,10)),('shells',(6,1),(8,31)),('acorns',(9,1),(12,10)),('mushrooms',(11,1),(11,30)),('maple',(11,16),(11,25)),('snow',(12,11),(2,24))]: fixed(key,start,end)
    else:
        for key,start,end in [('bamboo',(8,25),(11,30)),('cherry',(10,1),(10,10)),('acorns',(3,1),(6,10)),('mushrooms',(5,1),(5,31)),('maple',(5,16),(5,25)),('snow',(6,11),(8,24))]: fixed(key,start,end)
        add('shells',date(y,12,1),date(y+1,2,monthrange(y+1,2)[1]))
    for key,_,start,end,_ in SHOP: fixed(key,start,end)
    fixed('summer-solstice' if hemi=='north' else 'winter-solstice',(6,15),(6,21))
    fixed('winter-solstice' if hemi=='north' else 'summer-solstice',(12,15),(12,22))
    cheese=last(y,5,0); marine=nth(y,7,0,3)
    add('cheese',cheese-9*DAY,cheese); add('marine',marine-9*DAY,marine)
    add('venice',fest-21*DAY,fest+DAY)
    if y in LUNAR:
        lunar,dragon,cowherd,moon=(date(y,*md) for md in LUNAR[y])
        add('lunar-day',lunar)
        for key in ('lunar-shop','seollal'): add(key,lunar-2*DAY,lunar+5*DAY)
        for key,day in [('dano',dragon),('dragon-boat',dragon),('cowherd',cowherd),('moon',moon),('chuseok',moon)]: add(key,day-9*DAY,day)
    return rows


def calendar_events(year,hemi,today,month=0,group='all'):
    """Include previous year's carry-over events; don't duplicate occurrences."""
    start=date(year,month or 1,1)
    end=date(year,month,monthrange(year,month)[1]) if month else date(year,12,31)
    rows=[]
    for row in occurrences(year-1,hemi)+occurrences(year,hemi):
        if row['end']<start or row['start']>end or (group!='all' and row['group']!=group): continue
        row['status']='active' if row['start']<=today<=row['end'] else 'upcoming' if today<row['start'] else 'past'
        rows.append(row)
    return sorted(rows,key=lambda r:(r['start'],r['end'],r['title'],r['group']))


# Workbook labels are deliberately distinct from display names and curated
# reward lists. A seasonal association alone does not prove an item is a prize.
CATALOG_EVENT_TAGS = {
    'fishing': tuple('Fishing Tourney (' + season + ')' for season in ('Spring','Summer','Fall','Winter')),
    'bug-off': tuple(f'Bug-Off ({i})' for i in range(1,5)),
    'fireworks': tuple(f'Fireworks Show ({i})' for i in range(1,6)),
    'bunny-prep': ('Bunny Day (days before)',), 'bunny': ('Bunny Day',),
    'festivale-prep': ('Festivale (days before)',), 'festivale': ('Festivale',),
    'halloween-prep': ('Halloween (days before)',), 'halloween': ('Halloween',),
    'toy-prep': ('Toy Day (weeks before)','Toy Day (days before)','Toy Day (day after)'),
    'toy-day': ('Toy Day',), 'turkey': ('Turkey Day',),
    'turkey-after': ('Turkey Day (days after)',),
    'countdown': ('Countdown',), 'new-year': ("New Year's Day",),
    'lunar-day': ('Lunar New Year',), 'setsubun': ('Setsubun (Able Sisters)',),
    'valentine': ("Valentine's Day",), 'wedding-shop': ('Wedding Season (Nook Shopping)',),
    'lunar-shop': ('Lunar New Year (Nook Shopping)',),
    'valentine-shop': ("Valentine's Day (Nook Shopping)",),
    'setsubun-shop': ('Setsubun',), 'pi': ('π Day',),
    'new-year-shop': ("New Year's Day (Nook Shopping)",),
    'nye-shop': ("New Year's Eve",),
}
for key, info in INFO.items():
    if key not in CATALOG_EVENT_TAGS:
        CATALOG_EVENT_TAGS[key] = (info['recipe'] if info['group']=='season' else
                                   info['title'].replace('’', "'"),)

def catalog_event_matches(metadata, key):
    values = metadata.get('workbook_fields', {}).get('Season/Event', [])
    if not isinstance(values, list):
        return False
    tokens = {part.strip().casefold() for value in values if isinstance(value,str)
              for part in value.split(';')}
    return bool(tokens.intersection(tag.casefold() for tag in CATALOG_EVENT_TAGS.get(key, ())))

def recipe_matches(metadata,token):
    return token.casefold() in {part.strip().casefold() for part in str(metadata.get('season_event') or '').split(';')}
