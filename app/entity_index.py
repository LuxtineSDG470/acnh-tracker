"""Integrity binding shared by catalog encodings."""
import hashlib


def source_stamp(raw, payload):
    """Bind exact authoritative JSON to a particular encoded payload."""
    source=raw.encode('utf-8') if isinstance(raw,str) else b'\xff'+raw
    return hashlib.sha256(source+b'\x00'+payload).digest()


def source_matches(raw, payload, stamp):
    return (isinstance(raw,(str,bytes)) and isinstance(payload,bytes) and
            isinstance(stamp,bytes) and stamp==source_stamp(raw,payload))

