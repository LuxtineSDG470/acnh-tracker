"""Artwork wire identity and complete mapping projection."""
import hashlib
import unittest
from app import typed_codec as codec
from app.artwork_archives import original_id
from app.encoded_artwork import audit_artwork,asset_records,mapping_records
from app.entity_relationships import variation


class EncodedArtworkTests(unittest.TestCase):
    def fixture(self):
        url='https://example.invalid/item.png'
        asset=hashlib.sha256(url.encode()).hexdigest()
        unused_url='https://example.invalid/unused.png'
        unused=hashlib.sha256(unused_url.encode()).hexdigest()
        legacy='fish/A.png'
        original=original_id(legacy)
        digest='a'*64
        release={'archives':{'all/items.zip':{'assets':{
            asset:{'path':'spreadsheet/item.png','sha256':digest,'size':1},
            unused:{'path':'spreadsheet/unused.png','sha256':digest,'size':1},
            original:{'path':'original/fish/A.png','sha256':digest,'size':1,'legacy':legacy}
        }}}}
        base={'image_mappings':[['fish','A',legacy]]}
        art={'urls':{asset:url,unused:unused_url},'items':{'furniture':{'Chair':[
            {'asset':asset,'style':'item','variant':'Blue','custom_field':False},
            {'asset':asset,'style':'item','variant':'Red'}]}}}
        optional={'villagers':{'wolf1':{'artwork':[{'asset':asset,'style':'portrait'}]}}}
        registry={'furniture':{'Chair':[[['src1'],'Old blue','Blue',[]],[['src2'],'Red','Red',[]]]}}
        keys={('fish','A'),('furniture','Chair'),('villagers','wolf1')}
        return base,art,release,optional,registry,keys

    def test_asset_ref_wire(self):
        ref=codec.AssetRef('ab'*32)
        self.assertEqual(codec.encode(ref),codec.MAGIC+b'\x09'+bytes.fromhex(ref.key))
        self.assertEqual(codec.decode(codec.checked_payload(ref)),ref)
        for value in ('','AB'*32,'z'*64,123):
            with self.assertRaises(ValueError):
                codec.AssetRef(value)
        for wire in (b'\x09',b'\x09'+bytes(31),b'\x09'+bytes(33)):
            with self.assertRaises(ValueError):
                codec.decode(codec.MAGIC+wire)

    def test_distinct_assets_and_variations_survive_same_content(self):
        base,art,release,optional,registry,keys=self.fixture()
        result=audit_artwork(base,art,release,optional,registry,keys)
        self.assertEqual(result['assets'],3)
        self.assertEqual(result['mapped_assets'],2)
        self.assertEqual(result['unmapped_assets'],1)
        self.assertEqual(result['distinct_content_hashes'],1)
        self.assertEqual(result['active_variations'],2)
        self.assertEqual(result['counts']['optional_mappings'],1)
        assets={row['asset'].key for row in asset_records(release,art)}
        rows=list(mapping_records(base,art,optional,registry,assets,keys))
        self.assertEqual(rows[1]['variation'],variation('furniture','Chair','Old blue'))
        self.assertIs(rows[1]['fields']['custom_field'],False)
        self.assertEqual(rows[1]['asset'],rows[2]['asset'])
        self.assertNotEqual(rows[1]['variation'],rows[2]['variation'])
        self.assertEqual(result,audit_artwork(base,art,release,optional,registry,keys))

    def test_unknown_assets_and_unmapped_variations_rejected(self):
        base,art,release,optional,registry,keys=self.fixture()
        art['items']['furniture']['Chair'].pop()
        with self.assertRaisesRegex(ValueError,'variation artwork coverage'):
            audit_artwork(base,art,release,optional,registry,keys)
        art['items']['furniture']['Chair'][0]['asset']='f'*64
        with self.assertRaisesRegex(ValueError,'Unknown mapped artwork'):
            audit_artwork(base,art,release,optional,registry,keys)
