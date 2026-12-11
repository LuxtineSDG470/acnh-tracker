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


    def test_dictionary_ids_stable_across_append_and_wire_versions(self):
        first=c.build_dictionary([{'Name':'Nooks Cranny','Color':'Green'},
                                  {'Name':'Nooks Cranny','Color':'Green'}])
        value={'Name':'Nooks Cranny','Color':'Green','unknown':None,'literal':'One-off text'}
        wire=c.checked_payload(value,first)
        self.assertEqual(wire[:4],c.DICTIONARY_MAGIC)
        self.assertEqual(c.decode(wire,first),value)
        restored=c.Dictionary.from_manifest(c.decode(c.checked_payload(first.manifest())))
        self.assertEqual(c.decode(wire,restored),value)
        second=c.build_dictionary([{'A new field':'Another string'}]*2,first)
        self.assertEqual(second.fields[:len(first.fields)],first.fields)
        self.assertEqual(second.strings[:len(first.strings)],first.strings)
        self.assertEqual(c.decode(wire,second),value)
        self.assertEqual(c.decode(c.checked_payload(value,second),second),value)
        self.assertEqual(c.decode(c.encode(value),second),value)
        with self.assertRaises(ValueError):
            c.decode(wire)
        with self.assertRaises(ValueError):
            c.decode(wire,c.Dictionary(tuple(reversed(first.fields)),first.strings))
        with self.assertRaises(AttributeError):
            first._fields=()
        with self.assertRaises(AttributeError):
            del first._strings
        with self.assertRaises(TypeError):
            first.field_ids['New']=99
        with self.assertRaises(ValueError):
            c.Dictionary(['dup','dup'])

    def test_dictionary_reference_wire_and_malformed_ids(self):
        dictionary=c.Dictionary(['Name'],['Nooks Cranny'])
        header=c.DICTIONARY_MAGIC+b'\x01\x01'+dictionary.fingerprint(1,1)
        self.assertEqual(c.encode({'Name':'Nooks Cranny'},dictionary),header+bytes.fromhex('0B01010F0301'))
        self.assertEqual(c.decode(header+bytes.fromhex('0B01010F0301'),dictionary),{'Name':'Nooks Cranny'})
        for suffix in ('0F0300','0F0302','0B010200','0B0201000100','0F038100','0B0101'):
            with self.subTest(suffix=suffix),self.assertRaises(ValueError):
                c.decode(header+bytes.fromhex(suffix),dictionary)
        with self.assertRaises(ValueError):
            c.decode(c.MAGIC+bytes.fromhex('0F0301'),dictionary)
        with self.assertRaises(ValueError):
            c.decode(header[:-1]+bytes([header[-1]^1])+b'\x00',dictionary)

    def test_dictionary_savings_include_manifest(self):
        values=[{'Repeated field':'A long shared description','Other field':'A long shared description'}]*100
        dictionary=c.build_dictionary(values)
        self.assertLess(sum(len(c.checked_payload(value,dictionary)) for value in values)
                        +len(c.checked_payload(dictionary.manifest())),
                        sum(len(c.checked_payload(value)) for value in values))
