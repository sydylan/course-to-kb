#!/usr/bin/env python3
"""Sanity-check a set of transcripts before any writer starts, and find lessons that reuse a video.

    python3 transcript_check.py RAW_DIR [--min-wpm 60] [--overlap 0.3]

Scans every transcript.md / *.transcript.md / transcripts/*.srt under RAW_DIR and prints:
  - words, duration and words per minute per transcript, flagging low ones (a long lesson at 15 wpm is
    usually a little speech and then a silent screen recording) and very short ones;
  - pairs that reuse a video: their 5-gram sets overlap heavily, or their durations match to the second
    and the texts overlap a little (host captions and whisper make different errors on the same video,
    so exact 5-grams alone can miss it).
Both findings change what the writers are told, so run this before the write wave.
"""
import argparse
import glob
import json
import os
import re

STAMP = re.compile(r'^\**\[(\d+):(\d{2})(?::(\d{2}))?\]\**\s*', re.M)


def load(path):
    text = open(path, encoding='utf-8', errors='replace').read()
    if path.endswith('.srt') or path.endswith('.vtt'):
        times = [int(h) * 3600 + int(m) * 60 + int(s) for h, m, s in re.findall(r'(\d+):(\d{2}):(\d{2})[.,]\d+ -->', text)]
        body = re.sub(r'\d+:\d{2}:\d{2}[.,]\d+ --> [^\n]+', ' ', text)
        body = re.sub(r'^\d+\s*$', ' ', body, flags=re.M)
        dur = max(times) if times else 0
    else:
        dur = 0
        for h, m, s in STAMP.findall(text):
            t = (int(h) * 3600 + int(m) * 60 + int(s)) if s else (int(h) * 60 + int(m))
            dur = max(dur, t)
        body = STAMP.sub(' ', text.split('\n\n', 2)[-1] if text.startswith('# ') else text)
    # Prefer the platform's exact duration when the folder has a metadata file.
    exact = None
    for name, field in (('lesson.json', 'durationSeconds'), ('recording.json', 'duration')):
        meta = os.path.join(os.path.dirname(path), name)
        if os.path.exists(meta):
            with open(meta, encoding='utf-8') as f:
                exact = json.load(f).get(field)
    # Chinese, Japanese and Thai are written without spaces, so count each character.
    words = re.findall(r"[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff]|[^\W_\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff]+(?:'[^\W_]+)*", body.lower())
    return words, dur, exact


def grams(words, n=5):
    return set(' '.join(words[i:i + n]) for i in range(0, max(0, len(words) - n + 1)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('raw_dir')
    ap.add_argument('--min-wpm', type=float, default=60)
    ap.add_argument('--min-words', type=int, default=150)
    ap.add_argument('--overlap', type=float, default=0.3, help='fraction of the smaller transcript\'s 5-grams found in the other')
    ap.add_argument('--same-duration-overlap', type=float, default=0.08, help='overlap needed when durations match to the second')
    a = ap.parse_args()
    paths = sorted(set(glob.glob(os.path.join(glob.escape(a.raw_dir), '**', 'transcript.md'), recursive=True)
                       + glob.glob(os.path.join(glob.escape(a.raw_dir), '**', '*.transcript.md'), recursive=True)))
    if not paths:
        paths = sorted(glob.glob(os.path.join(glob.escape(a.raw_dir), '**', 'transcripts', '*.srt'), recursive=True))
    if not paths:
        raise SystemExit(f'no transcripts under {a.raw_dir}')
    data, exact_dur = {}, {}
    print(f'{"transcript":60s} {"words":>7} {"min":>6} {"wpm":>6}  flag')
    for p in paths:
        words, dur, exact = load(p)
        dur = exact or dur
        name = os.path.relpath(p, a.raw_dir).replace('/transcript.md', '').replace('.transcript.md', '')
        wpm = len(words) / (dur / 60) if dur else 0
        flag = ''
        if len(words) < a.min_words:
            flag = 'SHORT'
        elif dur and wpm < a.min_wpm:
            flag = 'LOW WPM (silent stretches? wrong audio?)'
        print(f'{name[:60]:60s} {len(words):7d} {dur / 60:6.1f} {wpm:6.0f}  {flag}')
        data[name] = grams(words)
        exact_dur[name] = exact if exact else None
    print('\nOverlapping transcripts (reused video, joined clips, or duplicate upload):')
    names = list(data)
    found = 0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            g1, g2 = data[names[i]], data[names[j]]
            if not g1 or not g2:
                continue
            small = min(len(g1), len(g2))
            if small < 30:
                continue
            frac = len(g1 & g2) / small
            d1, d2 = exact_dur[names[i]], exact_dur[names[j]]
            same_dur = d1 and d2 and abs(d1 - d2) <= 1
            if frac >= a.overlap or (same_dur and frac >= a.same_duration_overlap):
                found += 1
                note = '  (same duration)' if same_dur else ''
                print(f'  {frac:5.0%}  {names[i]}  ~  {names[j]}{note}')
    if not found:
        print('  none')


if __name__ == '__main__':
    main()
