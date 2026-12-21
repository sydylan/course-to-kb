#!/usr/bin/env python3
"""Extract the text of every PDF under a folder and, optionally, render every page to JPEG.

    python3 pdf_text.py RAW_DIR [--pages] [--width 1400]

For each X.pdf it writes X.extracted.txt (pypdf text with "--- page N ---" markers, top-level bullets
numbered) and with --pages a folder X.pages/ with one JPEG per page. Pages are rendered with poppler's
pdftoppm if it is installed, otherwise on a Mac with the bundled pdf_pages.swift.

Why both: the text layer misses tables, screenshots and diagrams; the page images miss nothing but
cannot be searched. The briefs tell writers and checkers to look at every page image.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from raw_store import write_text  # noqa: E402


def pages_renderer():
    """Return render(pdf, outdir, width) -> completed process."""
    if shutil.which('pdftoppm'):
        def render(pdf, outdir, width):
            os.makedirs(outdir, exist_ok=True)
            return subprocess.run(['pdftoppm', '-jpeg', '-scale-to-x', str(width), '-scale-to-y', '-1', pdf,
                                   os.path.join(outdir, 'page')], capture_output=True, text=True)
        return render
    if sys.platform != 'darwin' or not shutil.which('swiftc'):
        sys.exit('--pages needs poppler (brew install poppler, or apt install poppler-utils)')
    src = os.path.join(HERE, 'pdf_pages.swift')
    cache = os.path.expanduser('~/.cache/course-to-kb')
    binp = os.path.join(cache, 'pdf_pages')
    if not os.path.exists(binp) or os.path.getmtime(binp) < os.path.getmtime(src):
        os.makedirs(cache, exist_ok=True)
        p = subprocess.run(['swiftc', '-O', src, '-o', binp], capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit('swiftc failed: ' + p.stderr[-500:])
    return lambda pdf, outdir, width: subprocess.run([binp, pdf, outdir, str(width)], capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('raw_dir')
    ap.add_argument('--pages', action='store_true', help='also render page images')
    ap.add_argument('--width', type=int, default=1400)
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    try:
        import pypdf
    except ImportError:
        sys.exit('pypdf is missing; run scripts/check_tools.sh for the install command')
    renderer = pages_renderer() if a.pages else None
    pdfs = sorted(os.path.join(d, f) for d, _, files in os.walk(a.raw_dir) for f in files if f.lower().endswith('.pdf') and not f.startswith('.'))
    failed = 0
    for f in pdfs:
        out = f[:-4] + '.extracted.txt'
        if a.force or not os.path.exists(out):
            try:
                r = pypdf.PdfReader(f)
                parts = []
                for i, p in enumerate(r.pages, 1):
                    t = (p.extract_text() or '').strip()
                    parts.append(f'--- page {i} ---\n{t}')
                text = '\n\n'.join(parts)
                n_words = sum(len(p.split('---\n', 1)[1].split()) for p in parts)
                # Number top-level bullets so agents can cite "#57" without quoting the line.
                n = 0
                lines = []
                for line in text.split('\n'):
                    if re.match(r'^\s*[•\-\*]\s+\S', line):
                        n += 1
                        line = re.sub(r'^\s*[•\-\*]\s+', f'{n}. ', line)
                    lines.append(line)
                write_text(out, '\n'.join(lines) + '\n')
                print(f'text  {os.path.relpath(f, a.raw_dir)}  {len(r.pages)} pages, {n_words} words' + (f', {n} bullets' if n else ''))
            except Exception as e:
                print(f'ERR   {f}: {e}')
                failed += 1
        if renderer:
            pages_dir = f[:-4] + '.pages'
            if a.force or not os.path.isdir(pages_dir):
                part = pages_dir + '.part'
                shutil.rmtree(part, ignore_errors=True)
                p = renderer(f, part, a.width)
                if p.returncode == 0:
                    shutil.rmtree(pages_dir, ignore_errors=True)
                    os.replace(part, pages_dir)
                failed += p.returncode != 0
                n_img = len(glob.glob(os.path.join(glob.escape(pages_dir), '*.jpg')))
                print(f'pages {os.path.relpath(f, a.raw_dir)}  {n_img} images' + (f'  ERR {p.stderr.strip()[-200:]}' if p.returncode else ''))
    print(f'{len(pdfs)} PDFs, {failed} failed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
