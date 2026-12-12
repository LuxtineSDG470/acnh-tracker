"""Inventory the entire source-cell and presentation surface before encoding.

No source values are emitted: only counts, field labels, types and digests.
Inspect the actual OOXML, not the selective runtime importer, so cached
values, explicit blanks and shared-formula followers cannot disappear.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
import zipfile

ROOT=Path(__file__).resolve().parents[1]
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
EXCLUDED_SHEETS={'Unused Unique IDs','Editor Read Me','Read Me'}
REFERENCE_SHA256='d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
REFERENCE_COUNTS=dict(sheets=40,named_rows=28606,distinct_fields=352,
                      field_positions=1325,explicit_cells=1051368,
                      populated_cells=1029904,formula_cells=35422,
                      shared_formula_followers=180)


def json_bytes(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),
                      sort_keys=True).encode('utf-8')


def cell_content(cell, strings):
    """Retain lexical value, source type, formula metadata and style reference."""
    kind=cell.get('t','n')
    value=cell.find('m:v',NS)
    value=value.text if value is not None else None
    inline=cell.find('m:is',NS)
    if kind=='s' and value is not None:
        value=strings[int(value)]
    if inline is not None:
        value=''.join(t.text or '' for t in inline.findall('.//m:t',NS))
    formula=cell.find('m:f',NS)
    return (kind,value,None if formula is None else [formula.text,dict(formula.attrib)],
            cell.get('s'))


def source_inventory(path):
    """Census every data-sheet column and explicit source cell, with no allowlist."""
    counts=Counter()
    by_sheet={}
    fields={}
    digest=hashlib.sha256()
    with zipfile.ZipFile(path) as book:
        strings=[''.join(t.text or '' for t in item.findall('.//m:t',NS))
                 for item in ET.fromstring(book.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in book.namelist() else []
        rels={r.get('Id'):r.get('Target') for r in ET.fromstring(book.read('xl/_rels/workbook.xml.rels'))}
        for sheet in ET.fromstring(book.read('xl/workbook.xml')).find('m:sheets',NS):
            name=sheet.get('name')
            if name in EXCLUDED_SHEETS:
                continue
            if name in by_sheet:
                raise ValueError('Duplicate source sheet: '+name)
            target=rels[sheet.get(REL)]
            target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            rows=ET.fromstring(book.read(target)).find('m:sheetData',NS)
            if rows is None or not len(rows):
                raise ValueError('Missing source sheet header: '+name)
            header={}
            for cell in rows[0]:
                col=re.match(r'[A-Z]+',cell.get('r')).group()
                value=cell_content(cell,strings)[1]
                if value not in (None,''):
                    if col in header or value in header.values():
                        raise ValueError('Duplicate source header: '+name+'/'+value)
                    header[col]=value
            if 'Name' not in header.values():
                raise ValueError('Missing Name field: '+name)
            counts['field_positions']+=len(header)
            digest.update(json_bytes([name,list(header.items())])+b'\n')
            sheet_counts=Counter()
            field_counts={label:Counter() for label in header.values()}
            seen_rows=set()
            for row in list(rows)[1:]:
                row_id=row.get('r')
                if row_id in seen_rows:
                    raise ValueError('Duplicate source row: '+name+'/'+str(row_id))
                seen_rows.add(row_id)
                cells={}
                for cell in row:
                    coordinate=cell.get('r')
                    col=re.match(r'[A-Z]+',coordinate).group()
                    if col in cells:
                        raise ValueError('Duplicate source cell: '+name+'/'+coordinate)
                    cells[col]=(coordinate,cell_content(cell,strings))
                named=any(header.get(col)=='Name' and value[1] not in (None,'','NA','N/A')
                          for col,(_,value) in cells.items())
                sheet_counts['named_rows']+=int(named)
                for col,(coordinate,content) in cells.items():
                    kind,value,formula,style=content
                    sheet_counts['explicit_cells']+=1
                    digest.update(json_bytes([name,coordinate,content])+b'\n')
                    if value is None and formula is None:
                        continue
                    if col not in header or not named:
                        raise ValueError('Unlabeled cell or unnamed source row: '+name+'/'+coordinate)
                    stats=field_counts[header[col]]
                    sheet_counts['populated_cells']+=1
                    stats['populated_cells']+=1
                    stats['type:'+kind]+=1
                    if formula is not None:
                        sheet_counts['formula_cells']+=1
                        stats['formula_cells']+=1
                        if formula[0] is None and formula[1].get('t')=='shared':
                            sheet_counts['shared_formula_followers']+=1
                            stats['shared_formula_followers']+=1
                    if kind=='e':
                        sheet_counts['error_cells']+=1
                        stats['error_cells']+=1
            by_sheet[name]=dict(fields=list(header.values()),counts=dict(sheet_counts),
                                field_counts={key:dict(value) for key,value in field_counts.items()})
            counts.update(sheet_counts)
            for label,stats in field_counts.items():
                fields.setdefault(label,Counter()).update(stats)
    counts.update(sheets=len(by_sheet),distinct_fields=len(fields))
    # Explicit zeros keep the audit contract stable for absent formula types.
    for key in (*REFERENCE_COUNTS,'error_cells'):
        counts.setdefault(key,0)
    return dict(workbook_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                cell_inventory_sha256=digest.hexdigest(),counts=dict(counts),
                sheets=by_sheet,fields={key:dict(value) for key,value in sorted(fields.items())},
                workbook_reopened=True,encoded=False)


def verified_source_inventory(path):
    result=source_inventory(path)
    if result['workbook_sha256']!=REFERENCE_SHA256:
        raise ValueError('Encoding inventory requires the fingerprinted workbook')
    actual={key:result['counts'][key] for key in REFERENCE_COUNTS}
    if actual!=REFERENCE_COUNTS:
        raise ValueError('Complete source-cell inventory differs: '+str(actual))
    return result


def presentation_inventory(root=ROOT):
    """Census existing rendering code; not a claim it has become encoded."""
    from jinja2 import Environment,nodes
    from app import entity_schema as schema, card_presentation, query_presentation
    from app.typed_codec import checked_payload, build_dictionary, VERSION, DICTIONARY_VERSION
    env=Environment(extensions=['jinja2.ext.do','jinja2.ext.loopcontrols'])
    templates={}
    for path in sorted((root/'app/templates').rglob('*.html')):
        raw=path.read_bytes()
        tree=env.parse(raw.decode('utf-8'))
        counts=Counter(type(node).__name__ for node in tree.find_all(nodes.Node))
        templates[str(path.relative_to(root))]=dict(
            sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),nodes=dict(sorted(counts.items())),
            macros=sorted(node.name for node in tree.find_all(nodes.Macro)),
            blocks=sorted(node.name for node in tree.find_all(nodes.Block)))
    if 'app/templates/_item_card.html' not in templates:
        raise ValueError('Missing universal card template inventory')
    assets={}
    for path in sorted((root/'app/static').rglob('*')):
        if path.is_file() and path.suffix in ('.js','.css','.json','.svg'):
            raw=path.read_bytes()
            assets[str(path.relative_to(root))]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    registries={name:getattr(schema,name) for name in (
        'CARD_FIELDS','CARD_ACTIONS','DEFAULT_CARD_ACTION','CARD_PLACEHOLDERS',
        'RECIPE_ICONS','DASHBOARD_FIELDS','KIND_GROUPS','FILTER_SCHEMA',
        'FACETS','SEARCH_FIELDS','SEARCH_LIST_FIELDS','GLOBAL_SEARCH_ALIASES')}
    # A tuple-keyed alias map needs an explicit JSON-safe representation.
    registries['GLOBAL_SEARCH_ALIASES']=[
        [list(key),value] for key,value in registries['GLOBAL_SEARCH_ALIASES'].items()]
    card_wire=card_presentation.encoded_definitions()
    card_defs=card_presentation.decode_definitions(card_wire)
    query_wire=query_presentation.encoded_definitions()
    query_defs=query_presentation.decode_definitions(query_wire)
    typed=checked_payload(registries)
    dictionary=build_dictionary([registries])
    indexed=checked_payload(registries,dictionary)
    manifest=checked_payload(dictionary.manifest())
    return dict(templates=templates,static_assets=assets,registries=registries,
                registry_wire_version=VERSION,registry_roundtrip_bytes=len(typed),
                registry_roundtrip_sha256=hashlib.sha256(typed).hexdigest(),
                registry_dictionary=dict(version=DICTIONARY_VERSION,fields=len(dictionary.fields),
                    strings=len(dictionary.strings),record_bytes=len(indexed),manifest_bytes=len(manifest),
                    sha256=hashlib.sha256(indexed).hexdigest()),
                encoded_card_profiles=dict(version=card_defs['version'],categories=len(card_defs['cards'])-1,
                    features=len(card_defs['feature_ids']),components=len(card_defs['components']),
                    component_dispatch=True,layout_count=len(card_defs['cards']),
                    wire_bytes=len(card_wire),sha256=hashlib.sha256(card_wire).hexdigest()),
                encoded_query_profiles=dict(version=query_defs['version'],filters=len(query_defs['browser']['fields']),
                    facets=len(query_defs['facets']),sorts=len(query_defs['sorts']),
                    wire_bytes=len(query_wire),sha256=hashlib.sha256(query_wire).hexdigest()),
                template_count=len(templates),static_asset_count=len(assets),
                registry_count=len(registries),encoded=False,
                semantic_rule_conversion_complete=False)


def audit_encoding_inventory(workbook=None, root=ROOT):
    from app.entity_schema import WORKBOOK_SHEETS
    from scripts.import_spreadsheet import DETAIL_FIELDS
    source=verified_source_inventory(workbook) if workbook is not None else None
    if source is not None:
        if set(source['sheets'])!=set(WORKBOOK_SHEETS):
            raise ValueError('Complete source sheet classification differs')
        retained=set(DETAIL_FIELDS)
        source['legacy_detail_allowlist_overlap']=sorted(set(source['fields'])&retained)
        source['outside_legacy_detail_allowlist']=sorted(set(source['fields'])-retained)
    return dict(source=source,workbook_reopened=source is not None,
                presentation=presentation_inventory(root),
                full_encoding_complete=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workbook',type=Path)
    parser.add_argument('--source-only',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.source_only and args.workbook is None:
        parser.error('--source-only requires --workbook')
    result=verified_source_inventory(args.workbook) if args.source_only else audit_encoding_inventory(args.workbook)
    if args.output:
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    source=result if args.source_only else result['source']
    print('Source inventory:',source['counts'] if source is not None else 'workbook not supplied')
    if not args.source_only:
        print('Presentation inventory:',result['presentation']['template_count'],'templates,',
              result['presentation']['static_asset_count'],'static assets,',
              result['presentation']['registry_count'],'registries; not encoded')


if __name__=='__main__':
    main()
