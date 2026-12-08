"""Offline ACNH event calendar. Dates are local island calendar dates, inclusive.

References and supported lunar years are documented in EVENT_CALENDAR.md.
No network requests or database changes are needed for the calendar.
"""
from calendar import monthrange
from datetime import date, timedelta

DAY = timedelta(days=1)
GROUPS = {'island': 'Island events', 'season': 'Seasonal crafting', 'shopping': 'Nook Shopping',
          'calendar':'Calendar seasons', 'bloom':'Shrub blooming', 'zodiac':'Star-sign seasons'}
# Exact end dates from Seasons and Events (2000–2060), four rows in
# workbook order. Each token is MMDD. No extrapolation outside the source.
_LUNAR_DATES = (
    '0205 0124 0212 0201 0122 0209 0129 0218 0207 0126 0214 0203 0123 0210 0131 0219 0208 0128 0216 0205 0125 0212 0201 0122 0210 0129 0217 0206 0126 0213 0203 0123 0211 0131 0219 0208 0128 0215 0204 0124 0212 0201 0122 0210 0130 0217 0206 0126 0214 0202 0123 0211 0201 0219 0208 0128 0215 0204 0124 0212 0202',
    '0606 0625 0615 0604 0622 0611 0531 0619 0608 0528 0616 0606 0624 0613 0602 0620 0609 0530 0618 0607 0625 0614 0603 0622 0610 0531 0619 0609 0528 0616 0605 0624 0612 0601 0620 0610 0530 0618 0607 0527 0614 0603 0622 0611 0531 0619 0609 0529 0615 0604 0623 0613 0601 0620 0610 0530 0617 0606 0625 0614 0603',
    '0806 0825 0815 0804 0822 0811 0731 0819 0807 0826 0816 0806 0824 0813 0802 0820 0809 0828 0817 0807 0825 0814 0804 0822 0810 0829 0819 0808 0826 0816 0805 0824 0812 0801 0820 0810 0828 0817 0807 0826 0814 0803 0822 0811 0731 0819 0808 0827 0816 0805 0823 0813 0801 0820 0810 0829 0817 0806 0825 0814 0802',
    '0912 1001 0921 0911 0928 0918 1006 0925 0914 1003 0922 0912 0930 0919 0908 0927 0915 1004 0924 0913 1001 0921 0910 0929 0917 1006 0925 0915 1003 0922 0912 1001 0919 0908 0927 0916 1004 0924 0913 1002 0921 0910 0928 0917 1005 0925 0915 1004 0922 0911 0930 0919 0907 0926 0916 1005 0924 0913 1002 0921 0909',
)
LUNAR = {year: tuple((int(md[:2]),int(md[2:])) for md in tokens)
         for year,tokens in enumerate(zip(*(row.split() for row in _LUNAR_DATES),strict=True),2000)}

# Source row labels and exact hemisphere windows. Feb 29 means the last
# day of February, including in non-leap years.
EXTRA_SEASONS = (
    ('calendar-spring','Spring','calendar',(2,25),(5,31),(8,25),(11,30)),
    ('calendar-spring-shopping','Spring (shopping)','calendar',(3,1),(5,31),(9,1),(11,30)),
    ('calendar-summer','Summer','calendar',(6,1),(8,31),(12,1),(2,29)),
    ('calendar-summer-shopping','Summer (shopping)','calendar',(6,1),(8,31),(12,1),(2,29)),
    ('calendar-fall','Fall','calendar',(9,1),(11,25),(3,1),(5,25)),
    ('calendar-fall-shopping','Fall (shopping)','calendar',(9,1),(11,30),(3,1),(5,31)),
    ('calendar-winter','Winter','calendar',(11,26),(2,24),(5,26),(8,24)),
    ('calendar-winter-shopping','Winter (shopping)','calendar',(12,1),(2,29),(6,1),(8,31)),
    ('bloom-camellia','camellia','bloom',(1,1),(3,31),(6,16),(9,30)),
    ('bloom-azalea','azalea','bloom',(4,11),(5,31),(10,11),(11,30)),
    ('bloom-hydrangea','hydrangea','bloom',(6,1),(7,20),(12,1),(1,20)),
    ('bloom-plumeria','plumeria','bloom',(6,1),(9,20),(12,1),(3,20)),
    ('bloom-hibiscus','hibiscus','bloom',(7,21),(9,20),(1,21),(3,20)),
    ('bloom-tea-olive','tea olive','bloom',(9,21),(10,31),(3,21),(4,30)),
    ('bloom-holly','holly','bloom',(11,1),(12,31),(5,1),(6,15)),
)
STAR_SIGNS = (
    ('Pisces',(2,19),(3,20)),('Aries',(3,21),(4,19)),('Taurus',(4,20),(5,20)),
    ('Gemini',(5,21),(6,21)),('Cancer',(6,22),(7,22)),('Leo',(7,23),(8,22)),
    ('Virgo',(8,23),(9,22)),('Libra',(9,23),(10,23)),('Scorpio',(10,24),(11,22)),
    ('Sagittarius',(11,23),(12,21)),('Capricorn',(12,22),(1,19)),('Aquarius',(1,20),(2,18)),
)
# Dec 22 window is anchored in the preceding calendar year, not the
# Lunar New Year. Workbook labels the pig and boar items in the same window.
ZODIAC_ANIMALS = ('Ox','Tiger','Rabbit','Dragon','Snake','Horse',
                  'Sheep','Monkey','Rooster','Dog','Pig','Rat')
YEAR_SPECIFIC = frozenset(('new-year-2021','new-year-2022',
                           *('zodiac-shop-'+animal.lower() for animal in ZODIAC_ANIMALS)))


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


for key,label,group,*_ in EXTRA_SEASONS:
    define(key,label.capitalize(),group,'🌺' if group=='bloom' else '🍃',
           'Shrub blooming period.' if group=='bloom' else 'Island calendar or seasonal shop period.')
for sign,*_ in STAR_SIGNS:
    define('star-'+sign.lower(),sign+' season','zodiac','✨',
           'Star-sign crafting materials and related collectibles.',sign)
for animal in ZODIAC_ANIMALS:
    define('zodiac-shop-'+animal.lower(),'New Year — Year of the '+animal,'shopping','🛍️',
           'Year-specific zodiac figurine offer.')
for year in (2021,2022):
    define('new-year-'+str(year),'New Year '+str(year),'shopping','🛍️',
           'Historical year-specific celebratory arch.')
# The source expresses most periods as 5 AM to 5 AM the following day.
# Existing contest/reward-specific hours take precedence where documented.
for info in INFO.values():
    if not info['hours']:
        info['hours'] = '5 AM – 5 AM after the final day'
INFO['halloween-prep']['hours'] = 'Source: 5 AM – 5 PM (next-day overlap)'
INFO['turkey-after']['hours'] = 'Source: midnight – 5 AM (next-day overlap)'


def occurrences(y,hemi):
    rows=[]
    def add(key,start,end=None):
        rows.append(dict(INFO[key],start=start,end=end or start))
    def fixed(key,start,end=None):
        a=date(y,*start); end=end or start
        ey=y+int(end<start)
        b=date(ey,end[0],min(end[1],monthrange(ey,end[0])[1]))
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
    for key,_,group,ns,ne,ss,se in EXTRA_SEASONS:
        fixed(key,ns,ne) if hemi=='north' else fixed(key,ss,se)
    for sign,start,end in STAR_SIGNS:
        fixed('star-'+sign.lower(),start,end)
    if y in LUNAR:
        fixed('zodiac-shop-'+ZODIAC_ANIMALS[(y-2020)%12].lower(),(12,22),(1,5))
        if y in (2020,2021):
            fixed('new-year-'+str(y+1),(12,22),(1,5))
    for key,_,start,end,_ in SHOP: fixed(key,start,end)
    fixed('summer-solstice' if hemi=='north' else 'winter-solstice',(6,15),(6,21))
    fixed('winter-solstice' if hemi=='north' else 'summer-solstice',(12,15),(12,22))
    cheese=last(y,5,0); marine=nth(y,7,0,3)
    add('cheese',cheese-9*DAY,cheese)
    if y==2021: fixed('marine',(7,8),(7,22))
    else: add('marine',marine-9*DAY,marine)
    add('venice',fest-21*DAY,fest+DAY*(2 if y in (2000,2028,2044,2052,2060) else 1))
    if y in LUNAR:
        lunar,dragon,cowherd,moon=(date(y,*md) for md in LUNAR[y])
        add('lunar-day',lunar)
        for key in ('lunar-shop','seollal'): add(key,lunar-2*DAY,lunar+5*DAY)
        for key,day in [('dano',dragon),('dragon-boat',dragon),('cowherd',cowherd),('moon',moon),('chuseok',moon)]: add(key,day-9*DAY-(DAY if y==2014 and key=='chuseok' else timedelta()),day-(DAY if y==2014 and key=='chuseok' else timedelta()))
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
for key,label,*_ in EXTRA_SEASONS:
    CATALOG_EVENT_TAGS[key] = (label,)
for sign,*_ in STAR_SIGNS:
    CATALOG_EVENT_TAGS['star-'+sign.lower()] = (sign,)
for animal in ZODIAC_ANIMALS:
    CATALOG_EVENT_TAGS['zodiac-shop-'+animal.lower()] = (f"New Year's Day (Year of the {animal})",)
for year in (2021,2022):
    CATALOG_EVENT_TAGS['new-year-'+str(year)] = (f"New Year's Day ({year})",)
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
    values = [str(metadata.get('season_event') or '')]
    source = metadata.get('workbook_fields', {}).get('Season/Event', [])
    if isinstance(source,list): values.extend(v for v in source if isinstance(v,str))
    return token.casefold() in {part.strip().casefold() for value in values for part in value.split(';')}
