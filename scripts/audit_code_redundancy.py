"""Static redundancy candidates; a review aid, not an automatic deletion tool."""
import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import subprocess

from scripts.measure_codebase import ROOT, group, PRODUCTION


def audit(sources):
    # Count lexical references in source, tests and developer tools. A low
    # count is not proof of disuse: Flask/Jinja dispatch and reflection exist.
    references = Counter()
    definitions = []
    bodies = defaultdict(list)
    lines = defaultdict(list)
    coverage = Counter()
    for path, source in sources.items():
        category = group(path)
        references.update(re.findall(r'\b[A-Za-z_]\w*\b', source))
        if category not in PRODUCTION:
            continue
        coverage[category] += 1
        if path.endswith('.py'):
            tree = ast.parse(source, filename=path)
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                size = node.end_lineno-node.lineno+1
                entry = dict(path=path, name=node.name, line=node.lineno, lines=size,
                             decorated=bool(node.decorator_list))
                definitions.append(entry)
                body = node.body
                if (body and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)):
                    body = body[1:]
                if len(body) >= 2:
                    signature = ast.dump(ast.Module(body=body,type_ignores=[]))
                    bodies[signature].append(entry)
        # Long identical source lines can identify duplicated markup, CSS,
        # and browser instructions. Never treat cascade overrides or separate
        # offline/server implementations as automatically interchangeable.
        for number, raw in enumerate(source.splitlines(),1):
            line = raw.strip()
            if len(line)>=100:
                lines[line].append(dict(path=path,line=number))
    return dict(
        production_files_by_group=dict(coverage),
        python_functions=len(definitions),
        low_reference_candidates=sorted(
            [dict(row,references=references[row['name']]) for row in definitions
             if references[row['name']]<=1 and not row['decorated']
             and not row['name'].startswith('__')],
            key=lambda row:(-row['lines'],row['path'],row['line'])),
        identical_python_bodies=[rows for rows in bodies.values() if len(rows)>1],
        repeated_long_lines=sorted(
            [dict(text=line,locations=locations,repeat_bytes=len(line.encode())*(len(locations)-1))
             for line,locations in lines.items() if len(locations)>1],
            key=lambda row:-row['repeat_bytes']),
        automatic_deletion_safe=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    sources={path:(ROOT/path).read_text(encoding='utf-8') for path in paths
             if path and (group(path) in PRODUCTION or group(path) in ('tests','development_tools'))
             and Path(path).suffix in ('.py','.js','.html','.css')}
    report=audit(sources)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f"Redundancy audit: {sum(report['production_files_by_group'].values())} production files; "
          f"{report['python_functions']} Python functions; "
          f"{len(report['low_reference_candidates'])} low-reference candidates; "
          f"{len(report['identical_python_bodies'])} identical body groups; "
          f"{len(report['repeated_long_lines'])} repeated long-line groups. Manual review required.")


if __name__=='__main__':
    main()
