"""Optional villager roster from the independently audited workbook snapshot.

The internal NPC filename is the permanent key; the display name is metadata.
Reuse existing release asset IDs without moving archives or changing source maps.
"""
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from .identity import permanent_id

BUNDLE = Path(__file__).resolve().parent.parent/'bundle'
WORKBOOK_SHA256 = 'd9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
ROSTER_SHA256 = 'faf83ae79576246ba9286b990aece2fd5db4f76937f068bfb6743e6ffaf0cee7'
SPECIES = dict(ant='Anteater',bea='Bear',brd='Bird',bul='Bull',cat='Cat',
               cbr='Bear cub',chn='Chicken',cow='Cow',crd='Alligator',der='Deer',
               dog='Dog',duk='Duck',elp='Elephant',flg='Frog',goa='Goat',gor='Gorilla',
               ham='Hamster',hip='Hippo',hrs='Horse',kal='Koala',kgr='Kangaroo',
               lon='Lion',mnk='Monkey',mus='Mouse',ocp='Octopus',ost='Ostrich',
               pbr='Eagle',pgn='Penguin',pig='Pig',rbt='Rabbit',rhn='Rhinoceros',
               shp='Sheep',squ='Squirrel',tig='Tiger',wol='Wolf')
# Sanrio poster names are franchise names, not possessive villager names.
SANRIO = dict(rbt20='Toby',der10='Chelsea',shp14='Étoile',elp11='Chai',
              cbr18='Marty',gor11='Rilla')
HOST = 'https://nh-cdn.catalogue.ac/'
POSTER = re.compile(re.escape(HOST)+r'FtrIcon/PosterNpcNml([A-Za-z0-9]+)\.png')
STYLES = ('icon','portrait','house')


def build(overlay,art):
    """Check complete exact name/filename/artwork tuples against workbook evidence."""
    if overlay.get('workbook_sha256')!=WORKBOOK_SHA256:
        raise ValueError('Villager roster requires reconciliation for this workbook revision')
    by_filename = dict(SANRIO)
    urls = art['urls']
    for row in overlay['records']:
        if row['category']!='posters':
            continue
        name = row['metadata']['official_name']
        if not name.endswith("'s poster"):
            continue
        for entry in art['items'].get('posters',{}).get(row['name'],()):
            match = POSTER.fullmatch(urls[entry['asset']])
            if not match:
                continue
            filename = match[1].lower()
            if filename in by_filename:
                raise ValueError('Duplicate villager filename: '+filename)
            by_filename[filename] = name[:-9]
    roster = {}
    evidence = []
    for filename,name in sorted(by_filename.items()):
        prefix = re.sub(r'\d+$','',filename)
        species = SPECIES[prefix]
        sources = [HOST+'NpcIcon/'+filename+'.png',
                   HOST+'NpcBromide/NpcNml'+filename.capitalize()+'.png',
                   HOST+'houses/'+filename+'.png']
        assets = [hashlib.sha256(url.encode()).hexdigest() for url in sources]
        if any(urls.get(a)!=u for a,u in zip(assets,sources)):
            raise ValueError('Missing exact villager artwork source: '+filename)
        evidence.append([filename,name,*assets])
        roster[filename] = dict(name=name,species=species,
                               artwork=[dict(style=s,asset=a) for s,a in zip(STYLES,assets)])
    digest = hashlib.sha256(json.dumps(evidence,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (len(roster)!=417 or len({r['name'] for r in roster.values()})!=417
            or len({a for row in evidence for a in row[2:]})!=1251
            or digest!=ROSTER_SHA256):
        raise ValueError('Villager name/filename/artwork inventory differs from original workbook')
    return roster


@lru_cache(maxsize=1)
def roster():
    # Lazy import avoids the spreadsheet artwork lookup importing itself.
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_text(encoding='utf-8')),
                 spreadsheet.index())


def install(db_path):
    """Add roster keys only; never alter existing owned/history rows."""
    values = []
    for pos,(filename,row) in enumerate(sorted(roster().items(),key=lambda p:p[1]['name'].casefold()),1):
        meta = dict(official_name=row['name'],display_name=row['name'],kind=row['species'],
                    npc_filename=filename,collectible_id=permanent_id('villagers',filename),
                    roster_revision=ROSTER_SHA256)
        values.append(('villagers',filename,pos,None,json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before = db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
