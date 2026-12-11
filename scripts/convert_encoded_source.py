"""Convert every explicit game-data cell into a lossless ACV source package.

The workbook and generated package are private maintainer inputs/artifacts,
not public repository assets. This package is not yet the runtime catalog.
"""
import argparse
import hashlib
from itertools import islice, zip_longest
import os
from pathlib import Path
import re
import tempfile
from xml.etree import ElementTree as ET
import zipfile

from app import typed_codec as codec
from scripts.audit_encoding_inventory import (
    NS, REL, EXCLUDED_SHEETS, cell_content, source_inventory,
    verified_source_inventory,
)

FORMAT=1
CHUNK_ROWS=128
MANIFEST='manifest.acv'
DICTIONARY='dictionary.acv'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_records(path):
    """Yield styles, sheet headers and each source row in original order.

    Column labels live in the header; column keys and row number reconstruct
    exact coordinates. Every explicit cell, even blanks, keeps the original
    lexical value, source type, formula attributes and style index.
    """
    with zipfile.ZipFile(path) as book:
        if 'xl/styles.xml' in book.namelist():
            yield dict(kind='styles',data=book.read('xl/styles.xml'))
        strings=[''.join(t.text or '' for t in item.findall('.//m:t',NS))
                 for item in ET.fromstring(book.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in book.namelist() else []
        rels={r.get('Id'):r.get('Target') for r in ET.fromstring(book.read('xl/_rels/workbook.xml.rels'))}
        identities=set()
        for sheet in ET.fromstring(book.read('xl/workbook.xml')).find('m:sheets',NS):
            name=sheet.get('name')
            if name in EXCLUDED_SHEETS:
                continue
            target=rels[sheet.get(REL)]
            target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            rows=ET.fromstring(book.read(target)).find('m:sheetData',NS)
            header=None
            for row in rows:
                number=row.get('r')
                cells={}
                for cell in row:
                    coord=cell.get('r')
                    match=re.fullmatch(r'([A-Z]+)([0-9]+)',coord or '')
                    if not match or match[2]!=number or match[1] in cells:
                        raise ValueError('Invalid source coordinate: '+str(coord))
                    cells[match[1]]=cell_content(cell,strings)
                if header is None:
                    header={col:content[1] for col,content in cells.items()
                            if content[1] not in (None,'')}
                    columns={label:col for col,label in header.items()}
                    if len(header)!=len(columns) or 'Name' not in columns:
                        raise ValueError('Invalid source header: '+name)
                    yield dict(kind='header',sheet=name,row=number,columns=header,cells=cells)
                    continue
                source_id=cells.get(columns.get('Unique Entry ID'),(None,None))[1]
                row_name=cells.get(columns['Name'],(None,None))[1]
                if row_name not in (None,'','NA','N/A'):
                    if not source_id or source_id in identities:
                        raise ValueError('Missing or duplicate source ID: '+name+'/'+str(number))
                    identities.add(source_id)
                yield dict(kind='row',sheet=name,row=number,source_id=source_id,cells=cells)


def chunks(records):
    iterator=iter(records)
    while batch:=list(islice(iterator,CHUNK_ROWS)):
        yield batch


def load_header(book):
    names=book.namelist()
    if len(names)!=len(set(names)) or MANIFEST not in names or DICTIONARY not in names:
        raise ValueError('Invalid source package members')
    manifest=codec.decode(book.read(MANIFEST))
    if type(manifest) is not dict or manifest.get('format')!=FORMAT:
        raise ValueError('Unsupported source package version')
    raw=book.read(DICTIONARY)
    if sha(raw)!=manifest['dictionary_sha256']:
        raise ValueError('Source dictionary checksum mismatch')
    dictionary=codec.Dictionary.from_manifest(codec.decode(raw))
    expected=[f'chunks/{i:06d}.acv' for i in range(len(manifest['chunks']))]
    if [item['path'] for item in manifest['chunks']]!=expected or set(names)!={MANIFEST,DICTIONARY,*expected}:
        raise ValueError('Source package chunk inventory mismatch')
    return manifest,dictionary


def verify_package(workbook, package, *, reference=True, inventory=None):
    """Reopen both files and prove every batch has exactly the source values."""
    inventory=inventory if inventory is not None else (
        verified_source_inventory(workbook) if reference else source_inventory(workbook))
    with zipfile.ZipFile(package) as book:
        manifest,dictionary=load_header(book)
        for field in ('workbook_sha256','cell_inventory_sha256','counts'):
            if manifest[field]!=inventory[field]:
                raise ValueError('Source package inventory differs: '+field)
        records=0
        rows=0
        payload_bytes=0
        for batch,entry in zip_longest(chunks(source_records(workbook)),manifest['chunks']):
            if batch is None or entry is None:
                raise ValueError('Source package batch coverage differs')
            raw=book.read(entry['path'])
            if sha(raw)!=entry['sha256'] or len(batch)!=entry['records']:
                raise ValueError('Source package batch checksum/count differs')
            restored=codec.decode(raw,dictionary)
            if restored!=batch or codec.encode(batch,dictionary)!=raw:
                raise ValueError('Source package value or wire mismatch: '+entry['path'])
            records+=len(batch)
            rows+=sum(item['kind']=='row' for item in batch)
            payload_bytes+=len(raw)
        if (records,rows,payload_bytes)!=(manifest['records'],manifest['rows'],manifest['payload_bytes']):
            raise ValueError('Source package totals differ')
        if rows!=inventory['counts']['named_rows']:
            raise ValueError('Source package row coverage differs')
        return dict(rows=rows,records=records,counts=inventory['counts'],
                    chunks=len(manifest['chunks']),fields=len(dictionary.fields),
                    strings=len(dictionary.strings),payload_bytes=payload_bytes,
                    package_bytes=Path(package).stat().st_size,
                    workbook_sha256=inventory['workbook_sha256'],
                    cell_inventory_sha256=inventory['cell_inventory_sha256'])


def build_package(workbook, output, *, previous=None, reference=True):
    """Write privately, verify completely, then publish via atomic rename."""
    workbook=Path(workbook)
    output=Path(output)
    if output.exists():
        raise FileExistsError('Refusing to overwrite existing source package: '+str(output))
    inventory=verified_source_inventory(workbook) if reference else source_inventory(workbook)
    old=None
    if previous is not None:
        with zipfile.ZipFile(previous) as book:
            _,old=load_header(book)
    dictionary=codec.build_dictionary(source_records(workbook),previous=old)
    # Register all human field labels as well as the structural column keys.
    dictionary=dictionary.append(inventory['fields'],())
    dictionary_bytes=codec.checked_payload(dictionary.manifest())
    manifest=dict(format=FORMAT,workbook_sha256=inventory['workbook_sha256'],
                  cell_inventory_sha256=inventory['cell_inventory_sha256'],
                  counts=inventory['counts'],dictionary_sha256=sha(dictionary_bytes),
                  records=0,rows=0,payload_bytes=0,chunks=[])
    with tempfile.NamedTemporaryFile(prefix='.acnh-source-',suffix='.zip',
                                     dir=output.parent,delete=False) as tmp:
        temporary=Path(tmp.name)
    try:
        with zipfile.ZipFile(temporary,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as book:
            book.writestr(DICTIONARY,dictionary_bytes)
            for i,batch in enumerate(chunks(source_records(workbook))):
                payload=codec.checked_payload(batch,dictionary)
                path=f'chunks/{i:06d}.acv'
                book.writestr(path,payload)
                manifest['chunks'].append(dict(path=path,sha256=sha(payload),records=len(batch)))
                manifest['records']+=len(batch)
                manifest['rows']+=sum(item['kind']=='row' for item in batch)
                manifest['payload_bytes']+=len(payload)
            book.writestr(MANIFEST,codec.checked_payload(manifest))
        result=verify_package(workbook,temporary,reference=reference,inventory=inventory)
        if sha(workbook.read_bytes())!=inventory['workbook_sha256']:
            raise ValueError('Workbook changed during conversion')
        if output.exists():
            raise FileExistsError('Source package destination already exists')
        os.replace(temporary,output)
        return result
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workbook',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--previous',type=Path,help='Retain existing dictionary IDs')
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    if args.verify_only and args.previous:
        parser.error('--previous is only for building')
    result=(verify_package(args.workbook,args.output) if args.verify_only else
            build_package(args.workbook,args.output,previous=args.previous))
    print('Verified complete source package:',result)


if __name__=='__main__':
    main()
