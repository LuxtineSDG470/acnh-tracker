"""Lossless complete-value encoding and strict malformed-input checks."""
from datetime import date
from decimal import Decimal
import math
import unittest
from app import typed_codec as c


class TypedCodecTests(unittest.TestCase):
    def test_golden_wire_values(self):
        fixtures=((None,'00'),(False,'0100'),(True,'0101'),(0,'0200'),
                  (127,'027F'),(128,'028001'),(-1,'0301'),('', '0500'),
                  ('é','0502C3A9'),([], '0A00'),({}, '0B00'),
                  (b'\x00\xff','0E0200FF'),((), '0F0100'))
        for value,wire in fixtures:
            with self.subTest(value=value):
                payload=c.MAGIC+bytes.fromhex(wire)
                self.assertEqual(c.encode(value),payload)
                self.assertEqual(type(c.decode(payload)),type(value))
                self.assertEqual(c.decode(payload),value)

    def test_complete_nested_game_and_presentation_values(self):
        value={'Name':'あつまれ 🌱','price':0,'unlocked':False,'unknown':None,
               'empty':'','fields':['02',False,0,None,[],{}],
               'formula':(None,{'t':'shared','si':'12'}),'date':date(2026,12,11),
               'numbers':[Decimal('1.2300'),Decimal('-0.00'),-0.0,0.5,2**64-1,-(2**64-1)],
               'presentation':{'slots':(('image',1),('field','Name')),
                               'rules':[{'if':'present','field':'unknown'}]},
               'assets':b'\x00\x01\xff'}
        decoded=c.decode(c.checked_payload(value))
        self.assertEqual(decoded,value)
        self.assertEqual(list(decoded),list(value))
        self.assertNotIn('missing',decoded)
        self.assertEqual(decoded['numbers'][0].as_tuple(),Decimal('1.2300').as_tuple())
        self.assertEqual(decoded['numbers'][1].as_tuple(),Decimal('-0.00').as_tuple())
        self.assertEqual(math.copysign(1,decoded['numbers'][2]),-1)
        self.assertIs(type(decoded['fields'][1]),bool)
        self.assertIs(type(decoded['fields'][2]),int)
        self.assertIs(type(decoded['formula']),tuple)

    def test_invalid_wire_rejected(self):
        for wire in ('','01','0102','028000','0300','06','0502FFFE','0503AA',
                     '0A02','0B02016100016100','0F','0FFF','0000',
                     '02FFFFFFFFFFFFFFFFFF02','0403312E30'+'00'):
            with self.subTest(wire=wire),self.assertRaises(ValueError):
                c.decode(c.MAGIC+bytes.fromhex(wire))
        payload=c.encode({'text':'test','a':[True,None,42]})
        for end in range(len(payload)):
            with self.assertRaises(ValueError):
                c.decode(payload[:end])
        for invalid in (b'ACV\x02\x00',bytearray(payload),None):
            with self.assertRaises(ValueError):
                c.decode(invalid)

    def test_unsupported_and_complex_values_fail_closed(self):
        for value in (2**64,-2**64,float('nan'),float('inf'),Decimal('NaN'),
                      {1:'bad'},set(),object()):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):
                c.encode(value)
        cyclic=[]
        cyclic.append(cyclic)
        with self.assertRaises(ValueError):
            c.encode(cyclic)
        with self.assertRaises(ValueError):
            c.decode(c.MAGIC+b'\x0a\x01'*(c.MAX_DEPTH+1)+b'\x00')
        with self.assertRaises(ValueError):
            c.decode(c.MAGIC+b'\x0a'+c._varuint(c.MAX_VALUES+1))
