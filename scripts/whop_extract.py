#!/usr/bin/env python3
"""Unpack a Whop course bundle (from whop_capture.js step 4) into the raw layout.

    python3 whop_extract.py ~/Downloads/<community>-raw-bundle.json --out REPO/source/raw [--attachments]

Writes manifest.json, lessons.tsv and, per lesson, lessons/NN-slug/:
  lesson.json           metadata (no signed URLs)
  lesson-text.md        the text under the video, and any quiz questions
  captions.vtt          the video's own caption track, English if there is one
  transcript.md         the captions as ~30-second timestamped paragraphs
  attachments/          with --attachments: every attachment, downloaded from its signed URL
Then fill in the lessons without captions: transcribe_missing.py REPO/source/raw --bundle <the bundle>.
Run it again on a new capture to add lessons: known ones keep their numbers.
The bundle holds signed URLs that expire within hours. Keep it out of the repo and delete it afterwards.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raw_store import clean_url, load_manifest, next_number, replace_handout, save_manifest, store_captions, write_text  # noqa: E402
from vtt_tools import slugify  # noqa: E402


def pm_to_md(node):
    """ProseMirror JSON -> Markdown (paragraphs, headings, lists, task lists, quotes, links, bold, italic)."""
    t = node.get('type')
    kids = node.get('content') or []
    if t == 'doc':
        return '\n\n'.join(x for x in (pm_to_md(k) for k in kids) if x.strip()) + '\n'
    if t == 'text':
        s = node.get('text', '')
        link = None
        for m in node.get('marks') or []:
            if m['type'] == 'bold':
                s = f'**{s}**' if s.strip() else s
            elif m['type'] == 'italic':
                s = f'*{s}*' if s.strip() else s
            elif m['type'] == 'link':
                link = clean_url(m['attrs'].get('href'))
        return f'[{s}]({link})' if link else s
    if t == 'hardBreak':
        return '  \n'
    if t == 'image' or (node.get('attrs') or {}).get('src'):
        return '[image not captured]'
    if t == 'paragraph':
        return ''.join(pm_to_md(k) for k in kids)
    if t == 'heading':
        return '#' * (node.get('attrs') or {}).get('level', 2) + ' ' + ''.join(pm_to_md(k) for k in kids)
    if t == 'blockquote':
        return '\n'.join('> ' + l for l in '\n\n'.join(pm_to_md(k) for k in kids).split('\n'))
    if t in ('bulletList', 'orderedList', 'taskList'):
        out, start = [], (node.get('attrs') or {}).get('start', 1) or 1
        for i, k in enumerate(kids):
            bullet = f'{start + i}. ' if t == 'orderedList' else ('- [ ] ' if t == 'taskList' else '- ')
            lines = '\n\n'.join(pm_to_md(c) for c in (k.get('content') or [])).split('\n')
            out.append(bullet + lines[0] + ''.join('\n   ' + l for l in lines[1:]))
        return '\n'.join(out)
    if t in ('listItem', 'taskItem'):
        return '\n\n'.join(pm_to_md(k) for k in kids)
    return ''.join(pm_to_md(k) for k in kids)


def links_in(node, acc):
    for m in node.get('marks') or []:
        if m['type'] == 'link' and clean_url(m['attrs'].get('href')):
            acc.append((node.get('text', ''), clean_url(m['attrs'].get('href'))))
    for k in node.get('content') or []:
        links_in(k, acc)
    return acc


def embed_url(kind, ref):
    """A watchable link for a lesson whose video is hosted elsewhere."""
    if not ref:
        return None
    if str(ref).startswith('http'):
        return clean_url(ref)
    base = {'youtube': 'https://www.youtube.com/watch?v=', 'loom': 'https://www.loom.com/share/', 'vimeo': 'https://vimeo.com/'}.get((kind or '').lower())
    return base + str(ref) if base else None


def questions_md(questions):
    """Quiz questions as text. The exact fields vary, so take whatever reads like a question and its options."""
    out = []
    for q in questions:
        text = next((q[k] for k in ('question', 'questionText', 'title', 'text') if isinstance(q.get(k), str)), None)
        if text:
            options = next((v for v in q.values() if isinstance(v, list)), [])
            labels = [o if isinstance(o, str) else next((v for k, v in o.items() if k != 'id' and isinstance(v, str)), '') for o in options]
            out.append(f'- {text}' + ''.join(f'\n   - {x}' for x in labels if x))
    return '## Questions\n\n' + '\n'.join(out) + '\n' if out else ''


def download(url, dest):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=600) as resp, open(dest + '.part', 'wb') as f:
        shutil.copyfileobj(resp, f, 1 << 20)
    replace_handout(dest + '.part', dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bundle')
    ap.add_argument('--out', required=True, help="the knowledge base's source/raw folder")
    ap.add_argument('--attachments', action='store_true', help='download attachments (signed URLs expire within hours)')
    a = ap.parse_args()
    b = json.load(open(a.bundle, encoding='utf-8'))
    raw, community = a.out, b.get('community') or 'community'
    man = load_manifest(raw)
    man['fetchedAt'] = b['fetchedAt']
    known = {r['id']: r for r in man['lessons'] if r.get('id')}
    failed, empty = 0, []
    for lid in b['order']:
        r = b['lessons'].get(lid)
        if not r:
            print(f'  missing in bundle: {lid}')
            failed += 1
            continue
        meta, old, title = r['meta'], known.get(lid), (r.get('title') or 'Untitled').strip()
        n = old['n'] if old else next_number(man['lessons'])
        slug = old['slug'] if old else f"{n:02d}-{slugify(title) or 'untitled'}"
        d = os.path.join(raw, 'lessons', slug)
        os.makedirs(d, exist_ok=True)
        doc = json.loads(r['content']) if (r.get('content') or '').strip() else None
        text = (pm_to_md(doc) if doc else '').strip()
        quiz = questions_md(r.get('questions') or [])
        url = f"https://whop.com/{community}/{meta['exp']}/app/courses/{meta['course']}/lessons/{lid}/"
        files = list(r.get('attachments') or [])
        main_pdf = r.get('mainPdf')
        if isinstance(main_pdf, dict) and (main_pdf.get('source') or {}).get('url') and main_pdf.get('id') not in [x.get('id') for x in files if x.get('id')]:
            files.append({'filename': 'lesson.pdf', 'contentType': 'application/pdf', **main_pdf})
        seen, names = set(), []
        for x in files:
            name = re.sub(r'[/\\]', '_', x.get('filename') or '').lstrip('.') or 'attachment'
            base, ext = os.path.splitext(name)
            k = 2
            while name.lower() in seen:
                name, k = f'{base}-{k}{ext}', k + 1
            seen.add(name.lower())
            names.append(name)
        rec = {
            'n': n, 'slug': slug, 'id': lid, 'title': old['title'] if old else title,
            'course': meta['courseTitle'], 'courseId': meta['course'],
            'chapter': (meta.get('chapter') or '').strip(), 'url': url, 'durationSeconds': r.get('dur'),
            'createdAt': datetime.datetime.fromtimestamp(r['createdAt'], datetime.timezone.utc).strftime('%Y-%m-%d') if r.get('createdAt') else None,
            'hasCaptionTrack': False, 'hasText': bool(text or quiz), 'mediaPath': embed_url(r.get('embedType'), r.get('embedId')),
            'links': [{'text': t, 'href': h} for t, h in links_in(doc, [])] if doc else [],
            'attachments': [{'filename': nm, 'contentType': x.get('contentType') or '', 'bytes': int(x.get('byteSizeV2') or 0)} for nm, x in zip(names, files)],
        }
        if text or quiz:
            write_text(os.path.join(d, 'lesson-text.md'), f"# {rec['title']}\n\nSource: {url}\n\n" + '\n\n'.join(x for x in (text, quiz) if x) + '\n')
        if r.get('vtt'):
            lang = r.get('vttLang')
            made = "the video's own caption track" + (f' ({lang})' if lang else '') + ', auto-generated by the video host.'
            rec['transcriptWords'] = store_captions(d, '.vtt', r['vtt'], rec['title'], url, made)
            rec['hasCaptionTrack'] = bool(rec['transcriptWords'])
        if a.attachments:
            for nm, x in zip(names, files):
                fp = os.path.join(d, 'attachments', nm)
                os.makedirs(os.path.dirname(fp), exist_ok=True)
                if os.path.exists(fp) and os.path.getsize(fp) == int(x.get('byteSizeV2') or -1):
                    continue
                try:
                    download(x['source']['url'], fp)
                    print(f'  att ok  {slug}/{nm} {os.path.getsize(fp)}')
                except Exception as e:
                    failed += 1
                    print(f"  att ERR {slug}/{nm} {type(e).__name__} {getattr(e, 'code', '')} {re.sub(r'https?://[^ ]+', '<url>', str(getattr(e, 'reason', '')))}")
        if not (rec['durationSeconds'] or rec['mediaPath'] or rec['hasText'] or files):
            empty.append(slug + (f" (embed: {r['embedType']})" if r.get('embedType') else ''))
        write_text(os.path.join(d, 'lesson.json'), json.dumps(rec, indent=1, ensure_ascii=False))
        if old:
            man['lessons'][man['lessons'].index(old)] = rec
        else:
            man['lessons'].append(rec)
    save_manifest(raw, man)
    videos = [x for x in man['lessons'] if x.get('durationSeconds') or x.get('mediaPath')]
    print(f"lessons {len(man['lessons'])}, videos {len(videos)}, with captions {sum(1 for x in videos if x.get('hasCaptionTrack'))}")
    if empty:
        print('NOTHING CAPTURED for these; list them in kb/gaps.md: ' + ', '.join(empty))
    print('next: python3 transcribe_missing.py ' + raw + ' --bundle ' + a.bundle)
    if failed:
        sys.exit(f'{failed} ITEMS FAILED: keep the bundle and run this again, or capture it again if its links have expired')


if __name__ == '__main__':
    main()
