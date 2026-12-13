"""Measure committed application source against a fixed, reproducible baseline.

Count Git blob bytes, not disk allocation, generated files or compressed size.
The shipped-source total includes verification-only modules under app/ so that
moving their code around within the app cannot create an artificial reduction.
"""
import argparse
import json
from pathlib import Path, PurePosixPath
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASELINE_COMMIT = '02c7ed8b9bcf2484d247239f6ce7133afddf69ad'
BASELINE_BYTES = 567860
TARGET_BYTES = BASELINE_BYTES // 2
AUDIT_ONLY = frozenset(('app/encoding_equivalence.py', 'app/verify_installation.py'))
SOURCE_GROUPS = {'.py': 'python', '.js': 'javascript', '.html': 'templates', '.css': 'css'}
PRODUCTION = ('python', 'javascript', 'templates', 'css', 'entrypoints')


def group(path):
    suffix = PurePosixPath(path).suffix
    if path.startswith('app/'):
        return SOURCE_GROUPS.get(suffix, 'app_assets')
    if path in ('wsgi.py', 'docker_entrypoint.py'):
        return 'entrypoints'
    if path.startswith('validation/'):
        return 'tests'
    if path.startswith('scripts/'):
        return 'development_tools'
    if path.startswith('bundle/'):
        return 'bundled_data'
    if path.startswith('.github/') or path in ('Dockerfile', 'requirements.txt'):
        return 'build_and_ci'
    return 'other'


def inventory(entries):
    """Accept (repository-relative path, exact blob size) pairs."""
    groups = {}
    production = []
    for path, size in entries:
        category = group(path)
        row = groups.setdefault(category, dict(files=0, bytes=0))
        row['files'] += 1
        row['bytes'] += size
        if category in PRODUCTION:
            production.append(dict(path=path, bytes=size, group=category))
    total = sum(row['bytes'] for row in production)
    audit = sum(row['bytes'] for row in production if row['path'] in AUDIT_ONLY)
    return dict(
        baseline_commit=BASELINE_COMMIT, baseline_bytes=BASELINE_BYTES,
        target_bytes=TARGET_BYTES, production_bytes=total,
        production_files=len(production), audit_only_bytes=audit,
        runtime_and_shared_bytes=total-audit,
        delta_bytes=total-BASELINE_BYTES,
        reduction_percent=round(100*(BASELINE_BYTES-total)/BASELINE_BYTES, 2),
        remaining_to_target=max(0,total-TARGET_BYTES),
        groups=groups, production=sorted(production,key=lambda row:(-row['bytes'],row['path'])))


def committed_entries(ref,root=ROOT):
    raw=subprocess.check_output(['git','ls-tree','-r','-l','-z',ref],cwd=root)
    for entry in raw.split(b'\0'):
        if not entry:
            continue
        header,path=entry.split(b'\t',1)
        mode,kind,_,size=header.split()
        if kind==b'blob':
            yield path.decode('utf-8'),int(size)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref',default='HEAD')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=inventory(committed_entries(args.ref))
    result['commit']=subprocess.check_output(
        ['git','rev-parse','--verify',args.ref+'^{commit}'],cwd=ROOT,text=True).strip()
    if args.output:
        args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('## Production source size')
    print(f"Committed source: **{result['production_bytes']:,} bytes** across {result['production_files']} files.")
    print(f"Fixed baseline: {BASELINE_BYTES:,} bytes. Net change: {result['delta_bytes']:+,} bytes.")
    print(f"Reduction: {result['reduction_percent']:.2f}%. Half-size target: {TARGET_BYTES:,} bytes.")
    print(f"Verification-only source included above: {result['audit_only_bytes']:,} bytes.")
    print()
    print('| Source group | Files | Bytes |')
    print('| --- | ---: | ---: |')
    for category,row in sorted(result['groups'].items()):
        print(f"| {category} | {row['files']} | {row['bytes']:,} |")
    print('\nLargest production files:')
    for row in result['production'][:10]:
        print(f"- {row['path']}: {row['bytes']:,} bytes")


if __name__=='__main__':
    main()
