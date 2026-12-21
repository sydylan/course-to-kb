#!/usr/bin/env python3
"""Shared helpers for caption files: parse WebVTT/SRT, group cues into timestamped paragraphs, slugify.

Used by most of the other scripts. Also usable alone:

    python3 vtt_tools.py compact captions.vtt --title "3. Shaping the loaf" \
        --source "https://…" --made-from "the video's own English caption track" > transcript.md

The transcript.md format (one paragraph per ~30 s, each led by [m:ss] or [h:mm:ss]) is what the
notes-writing agents read and what find.py searches, so keep it stable.
"""
import argparse
import html
import re
import sys

STAMP = re.compile(r'^\[(\d+:\d{2}(?::\d{2})?)\]\s*')


TIME = re.compile(r'\s*(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})\s*-->')
TAG = re.compile(r'</?[a-zA-Z][^>]*>|<\d+:[\d:.]+>')  # "<i>", "<c.white>", "<00:01.500>", but not "x < 5"


def parse_cues(text):
    """Return [(start_seconds, text)] from WebVTT or SRT.

    Repeats within 15 s are dropped: whisper emits some, and YouTube's rolling captions repeat the
    previous line in every cue.
    """
    lines = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    vtt = lines[0].startswith('WEBVTT')
    cues, cur = [], None
    for i, line in enumerate(lines):
        m = TIME.match(line)
        if m:
            h, mi, s, ms = m.groups()
            cur = (int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, '0')) / 1000, [])
            cues.append(cur)
            continue
        if vtt and re.match(r'WEBVTT(\s|$)|X-TIMESTAMP-MAP=', line):  # streams are many small files joined up
            cur = None
        blank_before = i == 0 or not lines[i - 1].strip()
        if vtt and blank_before and re.match(r'(NOTE|STYLE|REGION)(\s|$)', line):
            cur = None
        if cur is None or not line.strip():
            continue
        if i + 1 < len(lines) and TIME.match(lines[i + 1]) and (blank_before or line.strip().isdecimal()):
            continue  # the number or name of the next cue
        clean = html.unescape(TAG.sub('', line)).strip()
        if clean:
            cur[1].append(clean)
    cues.sort(key=lambda c: c[0])
    out, prev, prev_start = [], [], None
    for start, body in cues:
        near = prev_start is not None and start - prev_start < 15
        new = body
        if near and body == prev:
            new = []
        elif near and prev:
            while new and new[0] == prev[-1]:
                new = new[1:]
        if body:
            prev, prev_start = body, start
        if new:
            out.append((start, ' '.join(new)))
    return out


def fmt_ts(sec, long=False):
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f'{h}:{m:02d}:{s:02d}' if (long or h) else f'{m}:{s:02d}'


SPEAKER = re.compile(r'-+\s*(?!\d)')  # "- Yes" is a new speaker, "-18 degrees" is not


def compact_transcript(cues, window=30, speaker_breaks=False):
    """Group cues into ~window-second paragraphs, each led by a timestamp.

    speaker_breaks=True also starts a new paragraph on a cue beginning with "-", which whisper
    uses when it hears a speaker change on multi-speaker calls.
    """
    if not cues:
        return ''
    long = cues[-1][0] >= 3600
    paras, cur, cur_start = [], [], None
    for start, txt in cues:
        if cur_start is None:
            cur_start = start
        new_speaker = speaker_breaks and SPEAKER.match(txt) and cur
        if cur and (start - cur_start >= window or new_speaker):
            paras.append((cur_start, ' '.join(cur)))
            cur, cur_start = [], start
        cur.append(SPEAKER.sub('', txt, count=1).strip() if (speaker_breaks and not cur and SPEAKER.match(txt)) else txt)
    if cur:
        paras.append((cur_start, ' '.join(cur)))
    return '\n\n'.join(f'[{fmt_ts(s, long)}] {t}' for s, t in paras) + '\n'


def transcript_md(title, source, made_from, cues, extra_header=''):
    """The standard transcript.md: title, Source line, Made-from line, then paragraphs."""
    head = f"# Transcript: {title}\n\nSource: {source}\n"
    if extra_header:
        head += extra_header.rstrip('\n') + '\n'
    head += f"Made from: {made_from}\n\n"
    return head + compact_transcript(cues)


def slugify(s, maxlen=60):
    s = (s or '').strip()
    s = re.sub(r'^\d+\.\s*', '', s)  # drop a leading "3. "
    s = s.lower().replace('&', ' and ').replace('+', ' ').replace("'", '').replace('’', '')
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    s = re.sub(r'-+', '-', s)
    return s[:maxlen].strip('-')


def words(cues):
    return sum(len(t.split()) for _, t in cues)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('compact', help='caption file -> transcript.md on stdout')
    c.add_argument('captions')
    c.add_argument('--title', required=True)
    c.add_argument('--source', required=True)
    c.add_argument('--made-from', default='the video\'s own caption track')
    c.add_argument('--window', type=int, default=30)
    c.add_argument('--speaker-breaks', action='store_true')
    s = sub.add_parser('slug', help='print a slug for a title')
    s.add_argument('title')
    a = ap.parse_args()
    if a.cmd == 'compact':
        cues = parse_cues(open(a.captions, encoding='utf-8', errors='replace').read())
        sys.stdout.write(transcript_md(a.title, a.source, a.made_from, cues) if a.window == 30 and not a.speaker_breaks
                         else f"# Transcript: {a.title}\n\nSource: {a.source}\nMade from: {a.made_from}\n\n" + compact_transcript(cues, a.window, a.speaker_breaks))
    else:
        print(slugify(a.title))


if __name__ == '__main__':
    main()
