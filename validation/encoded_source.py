"""Complete source package validation, including blank and formula cells."""
import tempfile
import unittest
from pathlib import Path
import zipfile
from app import typed_codec as codec
from scripts import convert_encoded_source as source


class EncodedSourceTests(unittest.TestCase):
    def fixture(self,path,extra=''):
        workbook='<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Fish" r:id="rId1"/></sheets></workbook>'
        rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'
        sheet='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Name</t></is></c><c r="B1" t="inlineStr"><is><t>Unique Entry ID</t></is></c><c r="C1" t="inlineStr"><is><t>Future field</t></is></c><c r="D1" t="inlineStr"><is><t>Image</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>Fish 🐟</t></is></c><c r="B2" t="inlineStr"><is><t>id-1</t></is></c><c r="C2" s="3"><v>0.00</v></c><c r="D2" t="str"><f t="shared" si="1" ref="D2:D3">IMAGE("url")</f><v>cached</v></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>Other</t></is></c><c r="B3" t="inlineStr"><is><t>id-2</t></is></c><c r="C3"/><c r="D3" t="str"><f t="shared" si="1"/></c></row>'+extra+'</sheetData></worksheet>'
        with zipfile.ZipFile(path,'w') as book:
            book.writestr('xl/workbook.xml',workbook)
            book.writestr('xl/_rels/workbook.xml.rels',rels)
            book.writestr('xl/worksheets/sheet1.xml',sheet)
            book.writestr('xl/styles.xml',b'<styleSheet/>')

    def test_complete_conversion_and_dictionary_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            workbook=root/'source.xlsx'
            first=root/'first.zip'
            second=root/'second.zip'
            self.fixture(workbook)
            result=source.build_package(workbook,first,reference=False)
            self.assertEqual(result['rows'],2)
            self.assertEqual(result['records'],4)
            self.assertEqual(result['counts']['explicit_cells'],8)
            self.assertEqual(result['counts']['populated_cells'],7)
            self.assertEqual(result['counts']['formula_cells'],2)
            self.assertEqual(source.verify_package(workbook,first,reference=False),result)
            with zipfile.ZipFile(first) as book:
                manifest,old=source.load_header(book)
                batch=codec.decode(book.read(manifest['chunks'][0]['path']),old)
                self.assertEqual(batch[0]['data'],b'<styleSheet/>')
                self.assertEqual(batch[1]['columns']['C'],'Future field')
                self.assertIn('Future field',old.field_ids)
                self.assertEqual(batch[2]['cells']['C'],('n','0.00',None,'3'))
                self.assertEqual(batch[3]['cells']['C'],('n',None,None,None))
                self.assertEqual(batch[3]['cells']['D'][2],[None,{'t':'shared','si':'1'}])
            with self.assertRaises(FileExistsError):
                source.build_package(workbook,first,reference=False)
            extra='<row r="4"><c r="A4" t="inlineStr"><is><t>Extra</t></is></c><c r="B4" t="inlineStr"><is><t>id-3</t></is></c></row>'
            self.fixture(workbook,extra)
            with self.assertRaisesRegex(ValueError,'inventory differs'):
                source.verify_package(workbook,first,reference=False)
            self.assertEqual(source.build_package(workbook,second,previous=first,reference=False)['rows'],3)
            with zipfile.ZipFile(second) as book:
                _,new=source.load_header(book)
                self.assertEqual(new.fields[:len(old.fields)],old.fields)
                self.assertEqual(new.strings[:len(old.strings)],old.strings)

    def test_corruption_and_failed_conversion_never_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            workbook=root/'source.xlsx'
            original=root/'good.zip'
            broken=root/'broken.zip'
            self.fixture(workbook)
            source.build_package(workbook,original,reference=False)
            with zipfile.ZipFile(original) as inp,zipfile.ZipFile(broken,'w') as out:
                for path in inp.namelist():
                    data=inp.read(path)
                    out.writestr(path,data+b'bad' if path.startswith('chunks/') else data)
            with self.assertRaisesRegex(ValueError,'checksum'):
                source.verify_package(workbook,broken,reference=False)
            self.fixture(workbook,'<row r="4"><c r="A4" t="inlineStr"><is><t>Duplicate</t></is></c><c r="B4" t="inlineStr"><is><t>id-1</t></is></c></row>')
            failed=root/'failed.zip'
            with self.assertRaisesRegex(ValueError,'duplicate source ID'):
                source.build_package(workbook,failed,reference=False)
            self.assertFalse(failed.exists())
