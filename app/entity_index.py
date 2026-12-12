"""Integrity binding shared by catalog encodings."""
import hashlib


def source_stamp(raw, payload):
    """Bind exact authoritative JSON to a particular encoded payload."""
    return hashlib.sha256(raw.encode('utf-8')+b'\x00'+payload).digest()


def source_matches(raw, payload, stamp):
    return (isinstance(raw,str) and isinstance(payload,bytes) and
            isinstance(stamp,bytes) and stamp==source_stamp(raw,payload))

