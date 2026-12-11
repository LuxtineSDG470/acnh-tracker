"""Versioned, lossless typed values for the complete entity and UI catalog.

This is a value wire format, not an ownership identity or an executable
instruction stream. V1/V2 classification codes remain unchanged. Tag bytes
are append-only; dictionary and reference tags are reserved for later phases.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
import math
import struct

MAGIC=b'ACV\x01'
VERSION=1
MAX_BYTES=16*1024*1024
MAX_VALUES=1_000_000
MAX_DEPTH=64
MAX_UINT=(1<<64)-1

NULL,BOOL,UINT,NEGATIVE,DECIMAL,TEXT=range(6)
ARRAY,OBJECT,DATE,BINARY,EXTENDED=0x0A,0x0B,0x0C,0x0E,0x0F
TUPLE,FLOAT=1,2


def _varuint(value):
    if type(value) is not int or not 0<=value<=MAX_UINT:
        raise ValueError('Unsigned integer exceeds wire range')
    result=bytearray()
    while value>=128:
        result.append((value&127)|128)
        value>>=7
    result.append(value)
    return result


class _Writer:
    def __init__(self):
        self.data=bytearray(MAGIC)
        self.remaining=MAX_VALUES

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
            self.tag(TEXT)
            self.text(value)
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
                self.text(key)
                self.value(child,depth+1)
        else:
            raise ValueError('Unsupported typed value: '+kind.__name__)


class _Reader:
    def __init__(self,data):
        if type(data) is not bytes or len(data)>MAX_BYTES or not data.startswith(MAGIC):
            raise ValueError('Invalid typed payload or unsupported version')
        self.data=data
        self.offset=len(MAGIC)
        self.remaining=MAX_VALUES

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
                key=self.text()
                if key in result:
                    raise ValueError('Duplicate typed object field')
                result[key]=self.value(depth+1)
            return result
        if tag==EXTENDED:
            extension=self.byte()
            if extension==TUPLE:
                return tuple(self.sequence(depth))
            if extension==FLOAT:
                value=struct.unpack('>d',self.take(8))[0]
                if not math.isfinite(value):
                    raise ValueError('Nonfinite float')
                return value
        raise ValueError('Unsupported typed tag')


def encode(value):
    """Encode nested typed values without JSON conversion or field allowlists."""
    writer=_Writer()
    writer.value(value)
    return bytes(writer.data)


def decode(payload):
    """Strict decoding; reject unknown tags, noncanonical and trailing bytes."""
    reader=_Reader(payload)
    value=reader.value()
    if reader.offset!=len(payload):
        raise ValueError('Trailing typed payload bytes')
    return value


def checked_payload(value):
    """Verify exact wire round-trip (including numeric types and map ordering)."""
    payload=encode(value)
    restored=decode(payload)
    if restored!=value or encode(restored)!=payload:
        raise ValueError('Typed value round-trip mismatch')
    return payload
