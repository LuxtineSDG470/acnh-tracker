"""Strict, reversible versioned hexadecimal projection of game metadata."""
from collections import Counter
import re

from . import entity_schema as schema
from .display import availability_mask, month_mask, month_string

HEX = re.compile(r'[0-9A-F]+\Z')


def ordinal(value, choices):
    return choices.index(value)+1 if value in choices else None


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


def integer(value):
    # Reject booleans, fractional values, sentinels and non-numeric labels.
    if type(value) is int:
        return value
    if isinstance(value,str) and re.fullmatch(r'[0-9]+(?:\.0+)?',value) and len(value)<=20:
        return int(value.split('.')[0])
    return None


def source_integer(metadata,key):
    fields=metadata.get('workbook_fields')
    values=fields.get(key) if isinstance(fields,dict) else None
    if not isinstance(values,list) or not values:
        return None
    parsed={integer(value) for value in values}
    return next(iter(parsed)) if len(parsed)==1 else None


def extract(metadata,field):
    method,key,arg=schema.EXTRACTORS[field]
    value=metadata.get(key)
    if method=='months':
        return availability_mask(metadata,key)
    if method=='mapping':
        return arg.get(value) if isinstance(value,str) else None
    if method=='enum':
        return ordinal(value,arg)
    if method=='boolean':
        return int(value) if type(value) is bool else None
    if method=='source_integer':
        return source_integer(metadata,key)
    if method=='integer':
        return integer(value)
    raise ValueError('Unknown extraction method: '+method)


def profile(category,version):
    if type(version) is not int or version not in schema.VERSION_PROFILES:
        raise ValueError('Unsupported entity schema version')
    if category not in schema.CLASSIFICATIONS:
        raise ValueError('Unknown entity classification: '+str(category))
    return schema.VERSION_PROFILES[version][category]


def project(category,metadata,version=schema.VERSION):
    fields=profile(category,version)
    if not isinstance(metadata,dict):
        raise ValueError('Entity metadata must be an object')
    field,choices=schema.SUBTYPES.get(category,('',()))
    subtype=ordinal(metadata.get(field),choices) or 0
    known,flags=source_flags(metadata)
    values=dict(source_known=known,source_flags=flags)
    for field in fields[2:]:
        value=extract(metadata,field)
        _,maximum=schema.FIELDS[field]
        values[field]=value if value is not None and 0<=value<=maximum else None
    return subtype,values


def pack(category,subtype,values,version=schema.VERSION):
    """AA B VV PP payload: classification, subtype, version, field presence."""
    fields=profile(category,version)
    choices=schema.SUBTYPES.get(category,('',()))[1]
    if type(subtype) is not int or not 0<=subtype<=len(choices):
        raise ValueError('Unknown entity subtype')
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
            if field in schema.NONZERO_FIELDS and value==0:
                raise ValueError('Unknown enum or habitat must be null: '+field)
            present|=1<<i
        payload.append(f'{value:0{width}X}')
    known=values['source_known']; flags=values['source_flags']
    if known is None or flags is None or flags & ~known:
        raise ValueError('Invalid source flag knowledge mask')
    width=schema.PRESENCE_WIDTH[version]
    return f'{schema.CLASSIFICATIONS[category]:02X}{subtype:X}{version:02X}{present:0{width}X}'+''.join(payload)


def encode(category,metadata,version=schema.VERSION):
    subtype,values=project(category,metadata,version)
    return pack(category,subtype,values,version)


def decode(code):
    if not isinstance(code,str) or len(code)<7 or not HEX.fullmatch(code):
        raise ValueError('Invalid hexadecimal entity code')
    category=schema.BY_CODE.get(int(code[:2],16))
    if category is None:
        raise ValueError('Unknown entity classification')
    subtype=int(code[2],16); version=int(code[3:5],16)
    fields=profile(category,version)
    offset=5+schema.PRESENCE_WIDTH[version]
    if len(code)<offset:
        raise ValueError('Truncated entity presence mask')
    present=int(code[5:offset],16)
    if present>>len(fields):
        raise ValueError('Unknown entity presence bits')
    values={}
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
    if offset!=len(code) or pack(category,subtype,values,version)!=code:
        raise ValueError('Noncanonical entity code')
    return dict(category=category,subtype=subtype,version=version,values=values)


def compact_code(code):
    """Canonical hex code as bytes; odd-length profiles use a zero low nibble."""
    decode(code)
    return bytes.fromhex(code+'0' if len(code)%2 else code)


def _compact_text(blob):
    """Recover the exact wire length before canonical validation."""
    if not isinstance(blob,bytes) or len(blob)<4:
        raise ValueError('Invalid compact entity code')
    raw=blob.hex().upper()
    category=schema.BY_CODE.get(int(raw[:2],16))
    version=int(raw[3:5],16)
    fields=profile(category,version)
    length=5+schema.PRESENCE_WIDTH[version]+sum(schema.FIELDS[field][0] for field in fields)
    if len(raw)!=length+length%2 or raw[length:] not in ('','0'):
        raise ValueError('Invalid compact entity length or padding')
    return raw[:length]


def decode_compact(blob):
    """Decode a compact payload once, retaining all canonical checks."""
    return decode(_compact_text(blob))


def expand_code(blob):
    """Recover the exact published hex code; reject padding and length errors."""
    code=_compact_text(blob)
    decode(code)
    return code


def audit_rows(rows):
    """Round-trip each input row. No writes, no identity changes, no inference."""
    counts=Counter(); known=Counter(); unknown=Counter(); unclassified_subtypes=Counter()
    source_known=Counter()
    hex_bytes=compact_bytes=0
    for category,name,metadata in rows:
        subtype,values=project(category,metadata)
        code=pack(category,subtype,values)
        decoded=decode(code)
        if decoded!=dict(category=category,subtype=subtype,version=schema.VERSION,values=values):
            raise ValueError(f'Entity round-trip mismatch: {category}/{name}')
        blob=compact_code(code)
        if expand_code(blob)!=code:
            raise ValueError(f'Compact entity round-trip mismatch: {category}/{name}')
        hex_bytes+=len(code)
        compact_bytes+=len(blob)
        counts[category]+=1
        for i,label in enumerate(schema.SOURCE_FLAGS):
            if values['source_known'] & (1<<i):
                source_known[category+'/'+label]+=1
        if category in schema.SUBTYPES and not subtype:
            unclassified_subtypes[category]+=1
        for field,value in values.items():
            if field=='source_known' or field=='source_flags':
                continue
            (known if value is not None else unknown)[category+'/'+field]+=1
    return dict(version=schema.VERSION,rows=sum(counts.values()),categories=dict(counts),
                hex_payload_bytes=hex_bytes,compact_payload_bytes=compact_bytes,
                known_fields=dict(known),unknown_fields=dict(unknown),source_known_fields=dict(source_known),
                unclassified_subtypes=dict(unclassified_subtypes))
