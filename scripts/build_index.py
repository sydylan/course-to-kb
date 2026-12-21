#!/usr/bin/env python3
"""Generate source/INDEX.md: every lesson, recording and document with its original link, notes file and raw folder.

    python3 build_index.py REPO_ROOT --name "Course name" --url https://... --owner "Teacher" --date "1 March 2026"

Reads source/raw/manifest.json (written by ingest_local.py or whop_extract.py), and if present
source/raw/recordings/manifest.json (loom_pipeline.py) and source/raw/documents/*/doc.json.
Prose about particular items belongs in the notes and kb/gaps.md, or in source/INDEX-extra.md, which
is appended as is.
"""
import argparse
import collections
import datetime
import json
import os
import re


def dur(s):
    if not s:
        return '–'
    s = int(round(s))
    h, r = divmod(s, 3600)
    m, sec = divmod(r, 60)
    return f'{h}:{m:02d}:{sec:02d}' if h else f'{m}:{sec:02d}'


def date(d):
    try:
        return datetime.datetime.strptime(d, '%Y-%m-%d').strftime('%d %b %Y').lstrip('0') if d else '–'
    except Exception:
        return d or '–'


AUDIO = ('.m4a', '.m4b', '.mp3', '.wav', '.aac', '.ogg', '.opus', '.flac', '.aiff', '.aif', '.wma')


def length(seconds):
    return f'{seconds / 3600:.1f} hours' if seconds >= 3600 else f'{max(1, round(seconds / 60))} minutes' if seconds >= 90 else f'{round(seconds)} seconds'


def cell(text):
    return re.sub(r'\s+', ' ', str(text)).replace('|', '\\|')


SECRET = re.compile(r'[?&#](pwd|passcode|password|(\w+[_-])?token|auth|signature|sig|key-pair-id|policy|expires|googleaccessid|x-(amz|goog)-[\w-]*)=', re.I)


def link(url):
    return f'[open]({url})' if url else 'local file'


def fmt(r):
    kind = 'Audio' if (r.get('mediaPath') or '').lower().endswith(AUDIO) else 'Video'
    played = r.get('durationSeconds') or r.get('mediaPath')
    base = (kind + (f", {dur(r['durationSeconds'])}" if r.get('durationSeconds') else '')) if played else 'Text'
    extra = []
    if r.get('hasText') and played:
        extra.append('text')
    if any(a.get('contentType') == 'application/pdf' for a in r.get('attachments') or []):
        extra.append('PDF')
    if any(str(a.get('contentType', '')).startswith('video/') for a in r.get('attachments') or []):
        extra.append('mp4')
    return base + (' + ' + ' + '.join(extra) if extra else '')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root')
    ap.add_argument('--raw')
    ap.add_argument('--name', required=True, help='course or community name')
    ap.add_argument('--url', default='', help='home page of the source, if it has one')
    ap.add_argument('--owner', default='')
    ap.add_argument('--date', required=True, help='collection date as it should read, e.g. "1 March 2026"')
    a = ap.parse_args()
    raw = a.raw or os.path.join(a.root, 'source', 'raw')
    mpath, lm_path = os.path.join(raw, 'manifest.json'), os.path.join(raw, 'recordings', 'manifest.json')
    if not os.path.exists(mpath) and not os.path.exists(lm_path):
        raise SystemExit(f'nothing collected in {raw} yet')
    man = json.load(open(mpath, encoding='utf-8')) if os.path.exists(mpath) else {'lessons': []}
    L = man['lessons']
    total = sum((r.get('durationSeconds') or 0) for r in L)
    local = {r['slug'] for r in L if os.path.exists(os.path.join(raw, 'lessons', r['slug'], 'whisper.vtt'))}
    n_cc = sum(1 for r in L if r.get('hasCaptionTrack') and r['slug'] not in local)
    out = [f"# Source index\n\nEverything collected from {a.name} as of **{a.date}**, with its notes file, its local raw copy and, where there is one, a link to the original. The originals are the reference of record for the knowledge base in [`../kb/`](../kb/).\n",
           '\n'.join(x for x in (f"- **Home:** {a.url}" if a.url else '', f"- **By:** {a.owner}" if a.owner else '',
                                "- **Access:** links to members-only pages open only when logged in." if any(re.match(r'https://(www\.)?(whop|skool)\.com/', r.get('url') or '') for r in L) else '') if x),
           f"- **Scale:** {len(L)} lessons, about {length(total)} of video and audio. {n_cc} came with captions; {len(local)} were transcribed locally.\n" if L else '',
           "## Raw copies kept locally\n",
           "[`raw/`](raw/) holds copies of the source material for personal reference: each lesson's own text, its caption track or a local transcript (`transcript.md`, in ~30-second timestamped paragraphs; the notes were written from it), and its attachments with a text extraction and page images. It is kept out of git by `.gitignore`.\n",
           "## Lessons\n" if L else '']
    courses = collections.OrderedDict()
    for r in L:
        courses.setdefault((r.get('course') or a.name, r.get('courseId')), collections.OrderedDict()).setdefault(r.get('chapter') or '', []).append(r)
    for (course, cid), chapters in courses.items():
        n = sum(len(v) for v in chapters.values())
        secs = sum((r.get('durationSeconds') or 0) for v in chapters.values() for r in v)
        out.append(f"### {course}\n")
        out.append(f"{n} lesson{'s' if n != 1 else ''}, about {length(secs)}\n")
        for ch, rows in chapters.items():
            if ch:
                out.append(f"#### {ch}\n")
            out.append('| # | Lesson | Format | Published | Transcript from | Original | KB notes | Raw |')
            out.append('|---|---|---|---|---|---|---|---|')
            for r in rows:
                src = 'local' if r['slug'] in local else 'captions' if r.get('hasCaptionTrack') else '–'
                out.append(f"| {r['n']:02d} | {cell(r['title'])} | {fmt(r)} | {date(r.get('createdAt'))} | {src} | {link(r.get('url'))} | [notes](../kb/lessons/{r['slug']}.md) | [raw](raw/lessons/{r['slug']}/) |")
            out.append('')
    if L:
        out.append('"Published" is the lesson\'s creation date on the platform, or the file\'s own date for a local file; a recording can be older than the date shown.\n')

    if os.path.exists(lm_path):
        lm = json.load(open(lm_path, encoding='utf-8'))['recordings']
        ltot = sum((x.get('duration') or 0) for x in lm)
        out.append('## Recordings\n')
        out.append(f"{len(lm)} recordings, about {length(ltot)}, each transcribed locally.\n")
        out.append('| # | Recording | Uploaded | Length | Original | KB notes | Raw |')
        out.append('|---|---|---|---|---|---|---|')
        for x in lm:
            out.append(f"| {x['slug'].split('-')[0]} | {cell(x['title'])} | {date(x.get('date'))} | {dur(x.get('duration'))} | [open]({x['url']}) | [notes](../kb/recordings/{x['slug']}.md) | [raw](raw/recordings/{x['slug']}/) |")
        out.append('')

    docs_dir = os.path.join(raw, 'documents')
    docs = []
    if os.path.isdir(docs_dir):
        for slug in sorted(os.listdir(docs_dir)):
            mp = os.path.join(docs_dir, slug, 'doc.json')
            if os.path.exists(mp):
                docs.append((slug, json.load(open(mp))))
    if docs:
        out.append('## Supplied documents\n')
        out.append('| Document | What it is | Received | Pages | KB notes | Raw |')
        out.append('|---|---|---|---|---|---|')
        for slug, d in docs:
            out.append(f"| {cell(d.get('title', slug))} | {cell(d.get('what', ''))} | {date(d.get('received'))} | {d.get('pages', '–')} | [notes](../kb/resources/{slug}.md) | [raw](raw/documents/{slug}/) |")
        out.append('')

    links = collections.OrderedDict()
    for r in L:
        for l in r.get('links') or []:
            h = (l.get('href') or '').strip()
            if h.startswith(('http://', 'https://')) and not SECRET.search(h):  # this file is tracked by git
                links.setdefault(h, []).append(r['n'])
    if links:
        out.append('## External links given in the lesson text\n')
        out.append('| Link | Lesson |')
        out.append('|---|---|')
        for h, ns in links.items():
            h = h.replace('|', '%7C')
            disp = h if len(h) <= 110 else h[:107] + '…'
            out.append(f"| [{disp}]({h}) | {', '.join(f'{n:02d}' for n in sorted(set(ns)))} |")
        out.append('')

    extra = os.path.join(a.root, 'source', 'INDEX-extra.md')
    if os.path.exists(extra):
        out.append(open(extra).read())
    os.makedirs(os.path.join(a.root, 'source'), exist_ok=True)
    p = os.path.join(a.root, 'source', 'INDEX.md')
    text = re.sub(r'\n{3,}', '\n\n', '\n'.join(out))
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    print('wrote', p)


if __name__ == '__main__':
    main()
