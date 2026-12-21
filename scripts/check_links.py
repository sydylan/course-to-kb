#!/usr/bin/env python3
"""Check that every relative Markdown link in a knowledge base resolves to a file.

    python3 check_links.py [REPO_ROOT] [--skip-raw]

Links into source/raw/ resolve only on the machine that holds the raw files; pass --skip-raw to
ignore them (for example on a fresh clone). kb/_reports/ is local-only and is not checked.
"""
import glob
import os
import re
import sys
from urllib.parse import unquote

if '-h' in sys.argv or '--help' in sys.argv:
    sys.exit(print(__doc__))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
root = os.path.abspath(args[0]) if args else os.getcwd()
skip_raw = '--skip-raw' in sys.argv
bad, total = [], 0

for f in glob.glob(os.path.join(glob.escape(root), '**', '*.md'), recursive=True):
    if f'{os.sep}source{os.sep}raw{os.sep}' in f or f'{os.sep}kb{os.sep}_reports{os.sep}' in f or f'{os.sep}.git{os.sep}' in f:
        continue
    text = open(f, encoding='utf-8').read()
    text = re.sub(r'```.*?```', '', text, flags=re.S)  # skip fenced code blocks
    text = re.sub(r'`[^`\n]*`', '', text)               # skip inline code (examples)
    links = re.findall(r'\]\(\s*(<[^>\n]*>|(?:[^()\n]|\([^()\n]*\))*)\)', text)
    links += re.findall(r'^\[[^\]]+\]:\s*(\S+)', text, flags=re.M)  # reference-style targets
    for link in links:
        link = re.sub(r'\s+(["\']).*\1$', '', link.strip()).strip('<>')  # [text](<target> "title")
        if link.startswith(('http://', 'https://', 'mailto:')):
            continue
        path = link.split('#')[0]
        if not path:
            continue
        target = os.path.normpath(os.path.join(os.path.dirname(f), path))
        if skip_raw and f'{os.sep}source{os.sep}raw' in target:
            continue
        total += 1
        if not os.path.exists(target) and not os.path.exists(unquote(target)):
            bad.append((os.path.relpath(f, root), link))

print(f'{total} relative links checked, {len(bad)} unresolved')
for f, link in bad:
    print(f'  {f}: {link}')
sys.exit(1 if bad else 0)
