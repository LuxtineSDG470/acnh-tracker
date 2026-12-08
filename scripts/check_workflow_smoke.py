"""Check shell blocks and embedded Python in this repository's CI workflow.

Uses the standard library and Bash, available on GitHub's Linux runners.
The workflow uses literal YAML run blocks with quoted Python heredocs.
"""
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/docker-publish.yml'


def check_workflow(path=WORKFLOW):
    lines = path.read_text(encoding='utf-8').splitlines()
    blocks = python_scripts = 0
    for i, line in enumerate(lines):
        match = re.fullmatch(r'( +)run: \|', line)
        if not match:
            continue
        prefix = match[1] + '  '
        body = []
        for row in lines[i + 1:]:
            if row.strip() and not row.startswith(prefix):
                break
            body.append(row[len(prefix):] if row.startswith(prefix) else '')
        script = '\n'.join(body) + '\n'
        subprocess.run([os.environ.get('BASH_EXECUTABLE', 'bash'), '-n'], input=script, text=True, check=True)
        blocks += 1
        for j, command in enumerate(body):
            heredoc = re.search(r"\bpython\s+-\s+<<'([A-Za-z_][A-Za-z_0-9]*)'\s*$", command)
            if not heredoc:
                continue
            end = body.index(heredoc[1], j + 1)
            # Preserve workflow line numbers in syntax errors.
            source = '\n' * (i + j + 2) + '\n'.join(body[j + 1:end]) + '\n'
            compile(source, str(path), 'exec')
            python_scripts += 1
    if not blocks or python_scripts < 2:
        raise ValueError('Expected shell blocks and both embedded Python smoke tests')
    return blocks, python_scripts


if __name__ == '__main__':
    blocks, scripts = check_workflow()
    print(f'Validated {blocks} shell blocks and {scripts} embedded Python smoke tests')
