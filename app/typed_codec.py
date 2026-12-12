"""Versioned, lossless typed values for the complete entity and UI catalog.

This is a value wire format, not an ownership identity or an executable
instruction stream. V1/V2 classification codes remain unchanged. Tag bytes
are append-only; dictionary references use a distinct versioned envelope.
"""
from datetime import date
from dataclasses import dataclass
import re
from decimal import Decimal, InvalidOperation
import math
import struct
import hashlib
from collections import Counter
from functools import lru_cache
from types import MappingProxyType

MAGIC=b'ACV\x01'
VERSION=1
DICTIONARY_MAGIC=b'ACV\x02'
DICTIONARY_VERSION=2
MAX_BYTES=16*1024*1024
MAX_VALUES=1_000_000
MAX_DEPTH=64
MAX_UINT=(1<<64)-1

NULL,BOOL,UINT,NEGATIVE,DECIMAL,TEXT=range(6)
ARRAY,OBJECT,DATE,BINARY,EXTENDED=0x0A,0x0B,0x0C,0x0E,0x0F
TUPLE,FLOAT,STRING_REF=1,2,3
ENTITY_REF,ASSET_REF=0x08,0x09


@dataclass(frozen=True)
class EntityRef:
    """Stable reference namespaces: collectible, variation, source, event,
    legacy reward, named group. Hash-based IDs retain their published spelling.
    """
    namespace: int
    key: str

    def __post_init__(self):
        if type(self.namespace) is not int or not 1<=self.namespace<=6 or type(self.key) is not str or not self.key:
            raise ValueError('Invalid entity reference')
        if self.namespace in (1,2):
            pattern=r'acnh-[0-9a-f]{64}' if self.namespace==1 else r'[0-9a-f]{64}'
            if not re.fullmatch(pattern,self.key):
                raise ValueError('Invalid permanent entity reference')


@dataclass(frozen=True)
class AssetRef:
    """Existing SHA-256 artwork ID, not the checksum of the image bytes."""
    key: str

    def __post_init__(self):
        if type(self.key) is not str or not re.fullmatch(r'[0-9a-f]{64}',self.key):
            raise ValueError('Invalid artwork reference')


def _varuint(value):
    if type(value) is not int or not 0<=value<=MAX_UINT:
        raise ValueError('Unsigned integer exceeds wire range')
    result=bytearray()
    while value>=128:
        result.append((value&127)|128)
        value>>=7
    result.append(value)
    return result


class Dictionary:
    """Immutable append-only field and string namespaces; IDs start at 1."""
    __slots__=('_fields','_strings','_field_ids','_string_ids')

    def __init__(self,fields=(),strings=()):
        for name,entries in (('fields',fields),('strings',strings)):
            entries=tuple(entries)
            if len(entries)>MAX_VALUES or any(type(x) is not str for x in entries):
                raise ValueError('Invalid dictionary entries: '+name)
            if len(set(entries))!=len(entries):
                raise ValueError('Duplicate dictionary entries: '+name)
            object.__setattr__(self,'_'+name,entries)
            object.__setattr__(self,'_'+name[:-1]+'_ids',
                               MappingProxyType({value:i for i,value in enumerate(entries,1)}))

    def __setattr__(self,name,value):
        raise AttributeError('Dictionary is immutable')

    def __delattr__(self,name):
        raise AttributeError('Dictionary is immutable')

    @property
    def fields(self):
        return self._fields

    @property
    def strings(self):
        return self._strings

    @property
    def field_ids(self):
        return self._field_ids

    @property
    def string_ids(self):
        return self._string_ids

    def manifest(self):
        return {'fields':self.fields,'strings':self.strings}

    @classmethod
    def from_manifest(cls,manifest):
        if (type(manifest) is not dict or set(manifest)!= {'fields','strings'} or
                any(type(manifest[key]) not in (list,tuple) for key in manifest)):
            raise ValueError('Invalid dictionary manifest')
        return cls(manifest['fields'],manifest['strings'])

    @lru_cache(maxsize=32)
    def fingerprint(self,field_count,string_count):
        """Bind a record to exactly the dictionary prefixes it may reference."""
        if not 0<=field_count<=len(self.fields) or not 0<=string_count<=len(self.strings):
            raise ValueError('Dictionary prefix unavailable')
        digest=hashlib.sha256(b'ACV-DICT\x01')
        for entries,count in ((self.fields,field_count),(self.strings,string_count)):
            digest.update(_varuint(count))
            for i in range(count):
                raw=entries[i].encode('utf-8')
                digest.update(_varuint(len(raw)))
                digest.update(raw)
        return digest.digest()

    def append(self,fields,strings):
        """Never sort or remove old entries; only new entries are ordered."""
        return Dictionary(self.fields+tuple(sorted(set(fields)-self.field_ids.keys())),
                          self.strings+tuple(sorted(set(strings)-self.string_ids.keys())))


def build_dictionary(values,previous=None):
    """Collect all object keys and repeated text, leaving one-off text literal."""
    fields=set()
    strings=Counter()
    def visit(value,depth=0):
        if depth>MAX_DEPTH:
            raise ValueError('Dictionary source complexity limit exceeded')
        if type(value) is dict:
            for key,child in value.items():
                if type(key) is not str:
                    raise ValueError('Typed object keys must be strings')
                fields.add(key)
                visit(child,depth+1)
        elif type(value) in (list,tuple):
            for child in value:
                visit(child,depth+1)
        elif type(value) is str:
            strings[value]+=1
    for value in values:
        visit(value)
    # Short values usually cost less as literal text than as reference + entry.
    repeated=(value for value,count in strings.items()
              if count>1 and len(value.encode('utf-8'))>=4)
    return (previous if previous is not None else Dictionary()).append(fields,repeated)


class _Writer:
    def __init__(self,dictionary=None):
        self.dictionary=dictionary
        self.data=bytearray(MAGIC if dictionary is None else DICTIONARY_MAGIC)
        self.remaining=MAX_VALUES
        if dictionary is not None:
            if not isinstance(dictionary,Dictionary):
                raise ValueError('Invalid dictionary')
            counts=(len(dictionary.fields),len(dictionary.strings))
            for count in counts:
                self.uint(count)
            self.put(dictionary.fingerprint(*counts))

    def put(self,data):
        if len(self.data)+len(data)>MAX_BYTES:
            raise ValueError('Typed payload too large')
        self.data.extend(data)

    def tag(self,*tags):
        self.put(bytes(tags))

    def uint(self,value):
        self.put(_varuint(value))

    def blob(self,data):
        self.uint(len(data))
        self.put(data)

    def text(self,value):
        self.blob(value.encode('utf-8'))

    def field(self,key):
        if self.dictionary is not None:
            identity=self.dictionary.field_ids.get(key,0)
            self.uint(identity)
            if identity:
                return
        self.text(key)

    def value(self,value,depth=0):
        self.remaining-=1
        if self.remaining<0 or depth>MAX_DEPTH:
            raise ValueError('Typed value complexity limit exceeded')
        kind=type(value)
        if value is None:
            self.tag(NULL)
        elif kind is bool:
            self.tag(BOOL,int(value))
        elif kind is int:
            self.tag(UINT if value>=0 else NEGATIVE)
            self.uint(abs(value))
        elif kind is Decimal:
            if not value.is_finite():
                raise ValueError('Nonfinite decimal')
            self.tag(DECIMAL)
            self.text(str(value))
        elif kind is str:
            identity=self.dictionary.string_ids.get(value,0) if self.dictionary is not None else 0
            if identity and 2+len(_varuint(identity))<1+len(_varuint(len(value.encode('utf-8'))))+len(value.encode('utf-8')):
                self.tag(EXTENDED,STRING_REF)
                self.uint(identity)
            else:
                self.tag(TEXT)
                self.text(value)
        elif kind is EntityRef:
            self.tag(ENTITY_REF,value.namespace)
            if value.namespace in (1,2):
                self.put(bytes.fromhex(value.key.removeprefix('acnh-')))
            else:
                self.text(value.key)
        elif kind is AssetRef:
            self.tag(ASSET_REF)
            self.put(bytes.fromhex(value.key))
        elif kind is bytes:
            self.tag(BINARY)
            self.blob(value)
        elif kind is date:
            self.tag(DATE)
            self.text(value.isoformat())
        elif kind is float:
            if not math.isfinite(value):
                raise ValueError('Nonfinite float')
            self.tag(EXTENDED,FLOAT)
            self.put(struct.pack('>d',value))
        elif kind in (list,tuple):
            if kind is list:
                self.tag(ARRAY)
            else:
                self.tag(EXTENDED,TUPLE)
            self.uint(len(value))
            for child in value:
                self.value(child,depth+1)
        elif kind is dict:
            self.tag(OBJECT)
            self.uint(len(value))
            for key,child in value.items():
                if type(key) is not str:
                    raise ValueError('Typed object keys must be strings')
                self.field(key)
                self.value(child,depth+1)
        else:
            raise ValueError('Unsupported typed value: '+kind.__name__)


class _Reader:
    def __init__(self,data,dictionary=None):
        if (type(data) is not bytes or len(data)>MAX_BYTES or
                data[:4] not in (MAGIC,DICTIONARY_MAGIC)):
            raise ValueError('Invalid typed payload or unsupported version')
        self.data=data
        self.offset=len(MAGIC)
        self.remaining=MAX_VALUES
        self.dictionary=None
        if data.startswith(DICTIONARY_MAGIC):
            if not isinstance(dictionary,Dictionary):
                raise ValueError('Dictionary required')
            self.dictionary=dictionary
            self.field_count=self.uint()
            self.string_count=self.uint()
            if self.take(32)!=dictionary.fingerprint(self.field_count,self.string_count):
                raise ValueError('Dictionary fingerprint mismatch')

    def take(self,size):
        end=self.offset+size
        if end>len(self.data):
            raise ValueError('Truncated typed payload')
        result=self.data[self.offset:end]
        self.offset=end
        return result

    def byte(self):
        return self.take(1)[0]

    def uint(self):
        start=self.offset
        value=0
        for shift in range(0,70,7):
            byte=self.byte()
            value|=(byte&127)<<shift
            if not byte&128:
                if value>MAX_UINT or self.data[start:self.offset]!=_varuint(value):
                    raise ValueError('Noncanonical unsigned integer')
                return value
        raise ValueError('Unsigned integer exceeds wire range')

    def blob(self):
        return self.take(self.uint())

    def text(self):
        try:
            return self.blob().decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ValueError('Invalid UTF-8 value') from exc

    def count(self):
        size=self.uint()
        if size>self.remaining or size>len(self.data)-self.offset:
            raise ValueError('Invalid typed container size')
        return size

    def reference(self,entries,count):
        identity=self.uint()
        if not 1<=identity<=count:
            raise ValueError('Unknown dictionary reference')
        return entries[identity-1]

    def field(self):
        if self.dictionary is not None:
            identity=self.uint()
            if identity:
                if identity>self.field_count:
                    raise ValueError('Unknown dictionary field reference')
                return self.dictionary.fields[identity-1]
        return self.text()

    def sequence(self,depth):
        return [self.value(depth+1) for _ in range(self.count())]

    def value(self,depth=0):
        self.remaining-=1
        if self.remaining<0 or depth>MAX_DEPTH:
            raise ValueError('Typed value complexity limit exceeded')
        tag=self.byte()
        if tag==NULL:
            return None
        if tag==BOOL:
            value=self.byte()
            if value not in (0,1):
                raise ValueError('Invalid boolean')
            return bool(value)
        if tag in (UINT,NEGATIVE):
            value=self.uint()
            if tag==NEGATIVE:
                if not value:
                    raise ValueError('Noncanonical negative zero')
                return -value
            return value
        if tag==DECIMAL:
            raw=self.text()
            try:
                value=Decimal(raw)
            except InvalidOperation as exc:
                raise ValueError('Invalid decimal') from exc
            if not value.is_finite() or str(value)!=raw:
                raise ValueError('Noncanonical decimal')
            return value
        if tag==TEXT:
            return self.text()
        if tag==ENTITY_REF:
            namespace=self.byte()
            if namespace in (1,2):
                key=('acnh-' if namespace==1 else '')+self.take(32).hex()
            elif namespace in (3,4,5,6):
                key=self.text()
            else:
                raise ValueError('Unknown entity reference namespace')
            return EntityRef(namespace,key)
        if tag==ASSET_REF:
            return AssetRef(self.take(32).hex())
        if tag==BINARY:
            return self.blob()
        if tag==DATE:
            raw=self.text()
            value=date.fromisoformat(raw)
            if value.isoformat()!=raw:
                raise ValueError('Noncanonical date')
            return value
        if tag==ARRAY:
            return self.sequence(depth)
        if tag==OBJECT:
            result={}
            for _ in range(self.count()):
                key=self.field()
                if key in result:
                    raise ValueError('Duplicate typed object field')
                result[key]=self.value(depth+1)
            return result
        if tag==EXTENDED:
            extension=self.byte()
            if extension==TUPLE:
                return tuple(self.sequence(depth))
            if extension==STRING_REF and self.dictionary is not None:
                return self.reference(self.dictionary.strings,self.string_count)
            if extension==FLOAT:
                value=struct.unpack('>d',self.take(8))[0]
                if not math.isfinite(value):
                    raise ValueError('Nonfinite float')
                return value
        raise ValueError('Unsupported typed tag')


def encode(value,dictionary=None):
    """Encode nested typed values without JSON conversion or field allowlists."""
    writer=_Writer(dictionary)
    writer.value(value)
    return bytes(writer.data)


def decode(payload,dictionary=None):
    """Strict decoding; reject unknown tags, noncanonical and trailing bytes."""
    reader=_Reader(payload,dictionary)
    value=reader.value()
    if reader.offset!=len(payload):
        raise ValueError('Trailing typed payload bytes')
    return value


def checked_payload(value,dictionary=None):
    """Verify exact wire round-trip (including numeric types and map ordering)."""
    payload=encode(value,dictionary)
    restored=decode(payload,dictionary)
    if restored!=value or encode(restored,dictionary)!=payload:
        raise ValueError('Typed value round-trip mismatch')
    return payload
