"""Reproduce the civil-date coverage of all 128 workbook calendar rows.

The reference is computed from the original workbook, not the runtime rules.
The workbook remains a private maintainer input; its projection digest is public.
"""
import hashlib
from calendar import month_abbr, monthrange
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from scripts.audit_version3 import WORKBOOK_SHA256
from app.events import occurrences, INFO

YEARS=range(2000,2061)
REFERENCE_DIGEST='cd5a7d3e1a1a4cbf7f88a57de3de804a3c9ad48214f742372ae9f6d93b3493cc'
REFERENCE_DAYS=340358
REFERENCE_KEYS=116
# One key per row, in the exact fingerprinted workbook order. Birthday has no
# fixed date; Toy Day phases share the existing toy-sale window.
SOURCE_KEYS=("""
calendar-spring calendar-spring-shopping calendar-summer calendar-summer-shopping
calendar-fall calendar-fall-shopping calendar-winter calendar-winter-shopping
bamboo cherry shells acorns mushrooms maple snow ornaments
bloom-camellia bloom-azalea bloom-hydrangea bloom-plumeria bloom-hibiscus bloom-tea-olive bloom-holly
star-pisces star-aries star-taurus star-gemini star-cancer star-leo star-virgo star-libra star-scorpio
star-sagittarius star-capricorn star-aquarius -
fishing fishing fishing fishing bug-off bug-off bug-off bug-off countdown new-year lunar-day
bunny-prep bunny may-day museum wedding fireworks fireworks fireworks fireworks fireworks
halloween-prep halloween turkey turkey-after nook-friday toy-prep toy-prep toy-prep toy-prep
festivale-prep festivale valentine fools singmogil prom nature children mothers cheese dano dragon-boat
international-children wedding-shop fathers summer-solstice tanabata marine bastille cowboy cowherd obon tomato
moon chuseok grape dead lantern shichi winter-solstice nye-shop omisoka silvester nochevieja new-year-shop
new-year-2021 new-year-2022 zodiac-shop-ox zodiac-shop-tiger zodiac-shop-rabbit zodiac-shop-dragon
zodiac-shop-snake zodiac-shop-horse zodiac-shop-sheep zodiac-shop-monkey zodiac-shop-rooster zodiac-shop-dog
zodiac-shop-pig zodiac-shop-rat shogatsu nanakusa venice big-game lunar-shop seollal groundhog
setsubun-shop setsubun valentine-shop hinamatsuri pi shamrock-shop
""").split()
DAY=timedelta(days=1)


def parse_window(value,year):
    if value=='NA':
        return None
    dates=[]
    for part in value.split(' – '):
        month,day=part.split()
        m=list(month_abbr).index(month)
        d=int(day)
        y=year+int(bool(dates) and (m,d)<(dates[0].month,dates[0].day))
        dates.append(date(y,m,min(d,monthrange(y,m)[1])))
    if len(dates) not in (1,2):
        raise ValueError('Invalid workbook calendar window: '+value)
    return dates[0],dates[-1]


def add_days(days,key,start,end):
    if end<start:
        raise ValueError('Calendar ends before it starts: '+key)
    for offset in range((end-start).days+1):
        days[key].add((start+DAY*offset).isoformat())


def append_projection(result,days,year,hemi):
    for key,values in days.items():
        result[key].extend(f'{year}|{hemi}|{value}' for value in sorted(values))


def source_projection(workbook):
    from scripts.import_spreadsheet import read_workbook
    if hashlib.sha256(Path(workbook).read_bytes()).hexdigest()!=WORKBOOK_SHA256:
        raise ValueError('Calendar workbook fingerprint differs from audited source')
    rows=[r for name,entries in read_workbook(workbook) if name=='Seasons and Events'
          for r in entries if r.get('Name') and r.get('Unique Entry ID')]
    if len(rows)!=128 or len(SOURCE_KEYS)!=128 or len({r['Unique Entry ID'] for r in rows})!=128:
        raise ValueError('Calendar source row inventory changed')
    result=defaultdict(list)
    for year in YEARS:
        for hemi in ('NH','SH'):
            days=defaultdict(set)
            for key,row in zip(SOURCE_KEYS,rows):
                window=parse_window(row[f'{year} {hemi}'],year)
                if not window:
                    continue
                if key=='-':
                    raise ValueError('Birthday unexpectedly has a fixed date')
                add_days(days,key,*window)
                if row['Name']=='Toy Day':
                    add_days(days,'toy-day',*window)
            # The existing tracker shows both shopping and island Shamrock
            # cards for the same source window. Do not count this as two rows.
            days['shamrock']=days['shamrock-shop'].copy()
            append_projection(result,days,year,hemi)
    return result


def runtime_projection():
    result=defaultdict(list)
    for year in YEARS:
        for hemi in ('NH','SH'):
            days=defaultdict(set)
            for row in occurrences(year,'north' if hemi=='NH' else 'south'):
                add_days(days,row['key'],row['start'],row['end'])
            append_projection(result,days,year,hemi)
    return result


def digest(projection):
    return hashlib.sha256('\n'.join(f'{key}|{line}' for key in sorted(projection)
                                   for line in projection[key]).encode()).hexdigest()


def audit_calendar(workbook=None):
    runtime=runtime_projection()
    actual=digest(runtime)
    if set(runtime)!=set(INFO) or len(runtime)!=REFERENCE_KEYS or sum(map(len,runtime.values()))!=REFERENCE_DAYS or actual!=REFERENCE_DIGEST:
        raise ValueError(f'Calendar civil-date projection differs from audited workbook: {len(runtime)} keys, {sum(map(len,runtime.values()))} days, {actual}')
    if workbook is not None:
        source=source_projection(workbook)
        if source!=runtime:
            differences=sorted(k for k in source.keys()|runtime.keys() if source.get(k)!=runtime.get(k))
            raise ValueError('Workbook/runtime calendar differences: '+', '.join(differences))
    return {'source_rows':128,'first_year':2000,'last_year':2060,'hemispheres':2,
            'event_keys':REFERENCE_KEYS,'event_key_days':REFERENCE_DAYS,
            'civil_date_digest':actual,'reference_verified':True,'workbook_reopened':workbook is not None,
            'birthday_fixed_date':False,'hours_verified':False}
