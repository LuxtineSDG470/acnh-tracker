"""Strict, reversible v1 hexadecimal projection of existing game metadata."""
from collections import Counter
import re

from . import entity_schema as schema
from .display import available_months

HEX = re.compile(r'[0-9A-F]+\Z')


def ordinal(value, choices):
    return choices.index(value)+1 if value in choices else None


def month_mask(value):
    if not isinstance(value,str) or len(value)!=12 or set(value)-{'0','1'}:
        return None
    return sum(1<<i for i,bit in enumerate(value) if bit=='1')


def month_string(mask):
    if mask is None:
        return None
    if type(mask) is not int or not 0<=mask<=0xFFF:
        raise ValueError('Invalid month mask')
    return ''.join('1' if mask & (1<<i) else '0' for i in range(12))


def source_flags(metadata):
    fields=metadata.get('workbook_fields')
    if not isinstance(fields,dict):
        fields={}
    known=value=0
    for i,label in enumerate(schema.SOURCE_FLAGS):
        values=fields.get(label)
        if isinstance(values,list) and values and all(v=='Yes' for v in values):
            known|=1<<i; value|=1<<i
        elif isinstance(values,list) and values and all(v=='No' for v in values):
            known|=1<<i
    return known,value


def project(category,metadata):
    if category not in schema.CLASSIFICATIONS:
        raise ValueError('Unknown entity classification: '+str(category))
    if not isinstance(metadata,dict):
        raise ValueError('Entity metadata must be an object')
    field,choices=schema.SUBTYPES.get(category,('',()))
    subtype=ordinal(metadata.get(field),choices) or 0
    known,flags=source_flags(metadata)
    values=dict(source_known=known,source_flags=flags)
    if category in ('fish','bugs','deepsea'):
        values.update(north_months=month_mask(available_months(metadata,'north')),
                      south_months=month_mask(available_months(metadata,'south')))
    if category=='fish':
        location=metadata.get('location')
        values['habitat']=schema.HABITATS.get(location) if isinstance(location,str) else None
    elif category=='bugs':
        values['weather']=ordinal(metadata.get('weather'),schema.WEATHER)
    elif category=='deepsea':
        values['movement']=ordinal(metadata.get('movement'),schema.MOVEMENT)
    elif category=='villagers':
        values['species']=ordinal(metadata.get('kind'),schema.SPECIES)
    elif category=='art':
        value=metadata.get('forgery')
        values['forgery']=int(value) if type(value) is bool else None
    return subtype,values


def pack(category,subtype,values):
    """AA B VV PP payload: classification, subtype, version, field presence."""
    if category not in schema.CLASSIFICATIONS:
        raise ValueError('Unknown entity classification: '+str(category))
    choices=schema.SUBTYPES.get(category,('',()))[1]
    if type(subtype) is not int or not 0<=subtype<=len(choices):
        raise ValueError('Unknown entity subtype')
    fields=schema.PROFILES[category]
    if not isinstance(values,dict) or set(values)!=set(fields):
        raise ValueError('Entity fields do not match schema')
    present=0; payload=[]
    for i,field in enumerate(fields):
        width,maximum=schema.FIELDS[field]
        value=values[field]
        if value is None:
            value=0
        elif type(value) is not int or not 0<=value<=maximum:
            raise ValueError('Invalid entity field: '+field)
        else:
            if field in ('weather','movement','species','habitat') and value==0:
                raise ValueError('Unknown enum or habitat must be null: '+field)
            present|=1<<i
        payload.append(f'{value:0{width}X}')
    known=values['source_known']; flags=values['source_flags']
    if known is None or flags is None or flags & ~known:
        raise ValueError('Invalid source flag knowledge mask')
    return f'{schema.CLASSIFICATIONS[category]:02X}{subtype:X}{schema.VERSION:02X}{present:02X}'+''.join(payload)


def encode(category,metadata):
    subtype,values=project(category,metadata)
    return pack(category,subtype,values)


def decode(code):
    if not isinstance(code,str) or len(code)<7 or not HEX.fullmatch(code):
        raise ValueError('Invalid hexadecimal entity code')
    category=schema.BY_CODE.get(int(code[:2],16))
    if category is None:
        raise ValueError('Unknown entity classification')
    subtype=int(code[2],16); version=int(code[3:5],16)
    if version!=schema.VERSION:
        raise ValueError('Unsupported entity schema version')
    present=int(code[5:7],16)
    fields=schema.PROFILES[category]
    if present>>len(fields):
        raise ValueError('Unknown entity presence bits')
    offset=7; values={}
    for i,field in enumerate(fields):
        width,_=schema.FIELDS[field]
        if len(code)<offset+width:
            raise ValueError('Truncated entity payload')
        value=int(code[offset:offset+width],16); offset+=width
        if not present & (1<<i):
            if value:
                raise ValueError('Noncanonical absent entity field')
            value=None
        values[field]=value
    if offset!=len(code) or pack(category,subtype,values)!=code:
        raise ValueError('Noncanonical entity code')
    return dict(category=category,subtype=subtype,version=version,values=values)


def audit_rows(rows):
    """Round-trip each input row. No writes, no identity changes, no inference."""
    counts=Counter(); known=Counter(); unknown=Counter(); unclassified_subtypes=Counter()
    for category,name,metadata in rows:
        subtype,values=project(category,metadata)
        code=encode(category,metadata)
        decoded=decode(code)
        if decoded!=dict(category=category,subtype=subtype,version=schema.VERSION,values=values):
            raise ValueError(f'Entity round-trip mismatch: {category}/{name}')
        counts[category]+=1
        if category in schema.SUBTYPES and not subtype:
            unclassified_subtypes[category]+=1
        for field,value in values.items():
            if field=='source_known' or field=='source_flags':
                continue
            (known if value is not None else unknown)[category+'/'+field]+=1
    return dict(version=schema.VERSION,rows=sum(counts.values()),categories=dict(counts),
                known_fields=dict(known),unknown_fields=dict(unknown),
                unclassified_subtypes=dict(unclassified_subtypes))
