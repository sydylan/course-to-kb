#!/usr/bin/env python3
"""Transcribe every lesson in a raw folder that has a video or audio but no transcript.md yet.

    python3 transcribe_missing.py REPO/source/raw [--prompt "names, terms"] [--jobs 2]
    python3 transcribe_missing.py REPO/source/raw --only 04-shaping [--mc0]     # redo one, replacing its transcript
    python3 transcribe_missing.py REPO/source/raw --bundle ~/Downloads/<community>-raw-bundle.json   # Whop

Shortest lessons first, so writers can start early. Safe to stop and rerun: finished lessons are
skipped. For Whop, run it the same day the bundle was made, because its stream links expire.
Writes whisper.vtt/.srt/.txt and transcript.md into each lesson folder.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from raw_store import load_manifest  # noqa: E402
from transcribe import public_source  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('raw')
    ap.add_argument('--bundle', help='Whop bundle holding the stream links')
    ap.add_argument('--prompt', default='', help='names, products and jargon to expect, comma-separated')
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--lang', default='en', help='spoken language, or auto')
    ap.add_argument('--model', help='path to another whisper.cpp model')
    ap.add_argument('--only', nargs='+', default=[], metavar='SLUG', help='redo these lessons even if they have a transcript')
    ap.add_argument('--mc0', action='store_true', help='fixes every line starting with the same name')
    ap.add_argument('--speaker-breaks', action='store_true', help='new paragraph where whisper hears a new speaker')
    a = ap.parse_args()
    if not os.path.exists(os.path.join(a.raw, 'manifest.json')):
        if os.path.exists(os.path.join(a.raw, 'recordings', 'manifest.json')):
            print('only recordings here; loom_pipeline.py has already transcribed them')
            return
        sys.exit(f'no manifest.json in {a.raw}; run a collector first')
    lessons = load_manifest(a.raw)['lessons']
    unknown = set(a.only) - {r['slug'] for r in lessons}
    if unknown:
        sys.exit('no such lesson: ' + ', '.join(sorted(unknown)))
    streams = {k: v.get('hls') for k, v in json.load(open(a.bundle))['lessons'].items()} if a.bundle else {}

    todo, no_source = [], []
    for r in sorted(lessons, key=lambda r: r.get('durationSeconds') or 0):
        d = os.path.join(a.raw, 'lessons', r['slug'])
        if a.only and r['slug'] not in a.only:
            continue
        if (os.path.exists(os.path.join(d, 'transcript.md')) and not a.only) or not (r.get('durationSeconds') or r.get('mediaPath')):
            continue
        src = streams.get(r.get('id')) or r.get('mediaPath')
        if src and (src.startswith('http') or os.path.exists(src)):
            todo.append((r, d, src))
        else:
            no_source.append(r['slug'])
    print(f'{len(todo)} to transcribe', flush=True)

    def one(job):
        r, d, src = job
        cmd = [sys.executable, os.path.join(HERE, 'transcribe.py'), src, '--out', d, '--stem', 'whisper', '--force', '--title=' + r['title'],
               '--source=' + (r.get('url') or public_source(src)), '--prompt=' + a.prompt, '--lang', a.lang, '--jobs', '1']
        cmd += ['--mc0'] * a.mc0 + ['--speaker-breaks'] * a.speaker_breaks
        if a.model:
            cmd += ['--model', a.model]
        p = subprocess.run(cmd, capture_output=True, text=True)
        made = os.path.join(d, 'whisper.transcript.md')
        if p.returncode == 0 and os.path.exists(made):
            os.replace(made, os.path.join(d, 'transcript.md'))
            print('ok   ' + r['slug'], flush=True)
            return True
        print(f"FAIL {r['slug']}  {(p.stdout + p.stderr).strip()[-300:]}", flush=True)
        return False

    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        results = list(ex.map(one, todo))
    for slug in no_source:
        print('NO SOURCE ' + slug + ' (media moved, or --bundle needed)')
    print(f'{sum(results)} done, {results.count(False)} failed, {len(no_source)} without a source')
    sys.exit(1 if False in results or no_source else 0)


if __name__ == '__main__':
    main()
