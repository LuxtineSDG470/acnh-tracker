"""Shared, validated staging for maintenance-only original artwork bundles."""
import json
import tempfile
import zipfile

from app.seed import original_images, inspect_bundled_data, IMAGE_PACK


def load_manifest(bundle, output):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    return json.loads((bundle/'catalog.json').read_text())


def write_json(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def write_artwork_bundle(bundle, output, manifest, added):
    """Preserve every original member and validate before exposing output.

    The two final file replacements are not a cross-file atomic transaction.
    The output is a review/staging artifact, never an active release.
    """
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.artwork-stage-',dir=output) as temp:
        from pathlib import Path
        stage=Path(temp)
        with original_images(bundle) as old, zipfile.ZipFile(stage/IMAGE_PACK,'w',zipfile.ZIP_DEFLATED) as new:
            for entry in old.infolist():
                if entry.filename in added:
                    raise ValueError(f'Duplicate artwork path: {entry.filename}')
                new.writestr(entry,old.read(entry.filename))
            for path,image in added.items():
                new.writestr(path,image)
        write_json(stage/'catalog.json',manifest)
        inspect_bundled_data(stage)
        for filename in (IMAGE_PACK,'catalog.json'):
            (stage/filename).replace(output/filename)


def exact_name_index(sheets):
    """Index source rows without collapsing ambiguous names."""
    index={}
    for category,rows in sheets.items():
        if not isinstance(rows,list):
            raise ValueError('Invalid source catalog')
        for row in rows:
            if isinstance(row,dict) and isinstance(row.get('name'),str):
                index.setdefault((category,row['name'].casefold()),[]).append(row)
    return index
