"""Source-verified proposed dispositions for the Other sheet, not runtime items.

All 122 Etc rows in the fingerprinted workbook are represented by 107 names.
The 16 present rows remain separate source IDs, not collectible checkmarks.
"""
from collections import Counter, defaultdict
from scripts.audit_version3 import id_digest

GROUPS = {
    "gatherable_material_candidate": "acorn;Aquarius fragment;Aries fragment;bamboo piece;blue feather;blue ornament;boot;Cancer fragment;Capricorn fragment;cherry-blossom petal;clay;conch;coral;cowrie;earth egg;empty can;Gemini fragment;giant clam;gold nugget;gold ornament;green feather;hardwood;iron nugget;large snowflake;large star fragment;leaf egg;Leo fragment;Libra fragment;manila clam;maple leaf;old tire;pearl;pine cone;Pisces fragment;purple feather;rainbow feather;red feather;red ornament;rusted part;Sagittarius fragment;sand dollar;Scorpius fragment;sea snail;sky egg;snowflake;softwood;star fragment;stone;stone egg;summer shell;Taurus fragment;tree branch;venus comb;Virgo fragment;wasp nest;water egg;wood;wood egg;young spring bamboo",
    "food_supply_candidate": "brown sugar;candy;flour;lollipop;spoiled turnips;sugar;turnips;whole-wheat flour",
    "utility_supply_candidate": "customizable phone case kit;customization kit;fish bait;fountain firework;medicine;pitfall seed;used fountain firework;souvenir chocolates",
    "exchange_item_candidate": "Bell voucher;Dream Bell exchange ticket;heart crystal;Nook Miles Ticket;Saharah Ticket;tailors ticket",
    "wrapping_supply_candidate": "black wrapping paper;blue wrapping paper;bokjumeoni lucky pouch;brown wrapping paper;chartreuse wrapping paper;festive wrapping paper;gold wrapping paper;gray wrapping paper;green wrapping paper;light-blue wrapping paper;lucky red envelope;mint wrapping paper;navy wrapping paper;orange wrapping paper;otoshidama envelope;pink wrapping paper;purple wrapping paper;red wrapping paper;white wrapping paper;yellow wrapping paper",
    "phone_case_candidate": "Paradise Planning case;Pocket Camp phone case",
    "operational_item": "Bell bag;Bell coin;gift;present"
}
REFERENCE_COUNTS = {
    "gatherable_material_candidate": 59,
    "food_supply_candidate": 8,
    "utility_supply_candidate": 8,
    "exchange_item_candidate": 6,
    "wrapping_supply_candidate": 20,
    "phone_case_candidate": 2,
    "operational_item": 19
}
REFERENCE_DIGESTS = {
    "gatherable_material_candidate": "687be154a0b0a4289af76b35e3ada72717b2706955197a54f86971f142a3c901",
    "food_supply_candidate": "17ccb13eb1930bf96cef83a9fe5a7803da1aacdd5282417990891363560763da",
    "utility_supply_candidate": "30e16b7fe0d978ff121131ee17333a327df26a9492fda9e6df0d4a636ba5083b",
    "exchange_item_candidate": "e0d63f11f8fa521b64826bcf32696964150c5a979dfdca50ac15e89a4236fffd",
    "wrapping_supply_candidate": "e63d7a2b1ac1ebeed0bd054b0e7b543490c9acefdb2a9bdde4003832774a5cb9",
    "phone_case_candidate": "1d395d47e99f28911f4fdfb76075f011b0d6d3bd0a2406113382f101c9121475",
    "operational_item": "6136bb9a97fe25215c4825f7b017d7ebe75992c545920c8b5d92888c3bfa8005"
}

def build_index():
    index={}
    for group,names in GROUPS.items():
        for name in names.split(';'):
            name=name.casefold()
            if name in index:
                raise ValueError('Duplicate miscellaneous classification: '+name)
            index[name]=group
    return index

INDEX=build_index()


def classify_etc(name):
    return INDEX.get(name.casefold(),'item_review')


def verify_etc(rows):
    counts=Counter()
    ids=defaultdict(list)
    for row in rows:
        if row['sheet']!='Other' or row.get('tag')!='Etc':
            continue
        category=classify_etc(row['name'])
        if row['disposition']!=category:
            raise ValueError('Miscellaneous disposition mismatch: '+row['name'])
        counts[category]+=1
        ids[category].append(row['source_id'])
    if dict(counts)!=REFERENCE_COUNTS or {k:id_digest(v) for k,v in ids.items()}!=REFERENCE_DIGESTS:
        raise ValueError('Miscellaneous source identity coverage changed: '+str(counts))
    return dict(counts)
