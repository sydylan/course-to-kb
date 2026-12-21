#!/usr/bin/env python3
"""Turn any folder of files into the raw layout: videos, audio, captions, PDFs, Markdown and text.

    python3 ingest_local.py FOLDER --out REPO/source/raw [--course "Name"] [--links links.tsv]

Files in the same folder that share a name become one lesson: "03 Shaping.mp4", "03 Shaping.srt" and
"03 Shaping.pdf" are a video, its captions and its handout. Subfolders become chapters. Videos and audio
stay where they are and are only referenced; everything else is copied. Files it cannot use are listed.

Per lesson it writes lessons/NN-slug/{lesson.json, captions.vtt|srt, transcript.md, lesson-text.md,
attachments/}, plus manifest.json and lessons.tsv. Then run transcribe_missing.py for lessons without
captions and pdf_text.py for the handouts.

Run it again after adding files, or on a second folder: known lessons keep their numbers, also when
files were renamed or moved, or a video was deleted after transcription, and new ones are added at the end.

links.tsv (optional), one per line:   <file name without extension><TAB><URL or nothing>[<TAB><title>[<TAB><chapter>]]
If several subfolders hold a file of that name, write "Subfolder/file name". Use the title and chapter to
replace ones that name a private person. Titles and chapters are fixed once a lesson exists.
Files named "... [youtubeid].mp4" by yt-dlp get their YouTube link without it.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raw_store import clean_url, fingerprint, load_manifest, next_number, read_text, replace_handout, save_manifest, store_captions, write_text, youtube_id  # noqa: E402
from vtt_tools import parse_cues, slugify  # noqa: E402
from transcribe import MEDIA  # noqa: E402

CAPTIONS = ('.vtt', '.srt')
SAME_LENGTH = 2  # seconds by which two copies of a recording may differ
TEXT = ('.md', '.txt')
LANG = re.compile(r'\.(ar|bg|ca|cs|da|de|el|en|es|et|fa|fi|fr|he|hi|hr|hu|id|it|ja|ko|lt|lv|ms|nb|nl|nn|no|pl|pt|ro|ru|sk|sl|sr|sv|ta|te|th|tr|uk|vi|zh)(-[A-Za-z0-9]+)?$', re.I)


def nfc(s):
    return unicodedata.normalize('NFC', s)


def natural(s):
    return [int(p) if p.isdecimal() else p.lower() for p in re.split(r'(\d+)', s)]


def title_of(stem):
    """A readable title. Drops "03 ", "3. " and "3 - ", but keeps "10 Ways to…", "5-Minute…", "2026 Tax…" and "3.5 …"."""
    yt = youtube_id(stem)
    t = re.sub(r'[\s_]*\[[\w-]{11}\]$', '', stem) if yt else stem
    if not t:
        return yt
    m = re.match(r'(?:\d+|NA)-\d{8}-(.+)', t)  # yt_playlist.sh writes "03-20260131-Title [id]"
    if m:
        return m.group(1).strip()
    m = re.match(r'(0\d{1,2}|\d{1,3}(?=\s*[.)_]|\s+[-–]|[-–]\s))[\s.\-_)–]+(.+)', t)
    if m and not re.match(r'\d+\.\d', t) and (m.group(1).startswith('0') or not m.group(2)[0].isdigit()):
        t = m.group(2)
    return (t if ' ' in t else re.sub(r'[-_]+', ' ', t).capitalize()).strip()


def date_of(stem, path):
    """The upload date in a yt_playlist.sh file name, else the file's own date."""
    m = re.match(r'(?:\d+|NA)-(\d{4})(\d{2})(\d{2})-', stem)
    return '-'.join(m.groups()) if m else datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def duration(path):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                             capture_output=True, text=True).stdout
        return round(float(out), 1)
    except (OSError, ValueError):
        return None


def collect(src, kb, known_paths):
    """Return ([item], [unusable files]). An item is one lesson: files in one folder that share a name.

    known_paths: the recordings of existing lessons, which stay the main file if another type is added.
    """
    items, unused, visited = [], [], set()
    for folder, dirs, files in os.walk(src, followlinks=True):
        real = os.path.realpath(folder)
        if real in visited or real == kb or real.startswith(kb + os.sep) or (folder != src and os.path.exists(os.path.join(folder, 'source', 'raw'))):
            dirs[:] = []
            continue
        visited.add(real)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        rel = '' if folder == src else nfc(os.path.relpath(folder, src))
        files = sorted(f for f in files if not f.startswith('.') and not f.endswith('.info.json'))
        items += items_in(folder, rel, files, known_paths, unused)
    return items, unused


def items_in(folder, rel, files, known_paths, unused):
    ext = {f: os.path.splitext(f)[1].lower() for f in files}
    base = {f: os.path.splitext(nfc(f))[0] for f in files}
    names = {nfc(f).casefold() for f in files}
    ours = {b for b in {nfc(f)[:-len('.transcript.md')].casefold() for f in files if f.endswith('.transcript.md')}
            if b + '.vtt' in names or b + '.srt' in names}  # transcribed by transcribe.py
    media = [f for f in files if ext[f] in MEDIA]
    caps = [f for f in files if ext[f] in CAPTIONS]
    items = {}

    def item(stem):
        return items.setdefault(stem.casefold(), {'rel': rel, 'stem': stem, 'media': [], 'caps': [], 'texts': [], 'pdfs': [], 'ours': stem.casefold() in ours})

    def without_suffix(name):
        """"Talk.en" and "Talk.English" belong to "Talk"; "3.5 Percent" does not belong to "3"."""
        m = re.match(r'(.+)\.[A-Za-z][\w-]*$', name)
        return m.group(1) if m else name

    def from_whisper(txt):
        """Whisper's own .txt holds only words that are in its captions. Anyone's notes hold others."""
        cap = next(f for f in caps if base[f].casefold() == base[txt].casefold())
        said, wrote = (set(re.findall(r'\w+', read_text(os.path.join(folder, f)).lower())) for f in (cap, txt))
        return wrote <= said

    # A caption file may name its recording in full, "Talk.mp3.srt", which settles which "Talk" it is for.
    full = {}
    for c in caps:
        full[c] = next((m for n in (base[c], without_suffix(base[c])) for m in media if nfc(m).casefold() == n.casefold()), None)
    placed = {}
    for stem in dict.fromkeys(base[m].casefold() for m in media):
        same = [m for m in media if base[m].casefold() == stem]
        first = min(same, key=lambda m: (os.path.join(folder, m).casefold() not in known_paths, m not in full.values(), m))
        it = item(base[first])
        it['media'] = [os.path.join(folder, first)]
        placed[first] = it
        for other in same:
            if other == first:
                continue
            d1, d2 = duration(it['media'][0]), duration(os.path.join(folder, other))
            known = os.path.join(folder, other).casefold() in known_paths
            if known or (d1 is not None and d2 is not None and abs(d1 - d2) > SAME_LENGTH):
                placed[other] = item(nfc(other))
                placed[other]['media'] = [os.path.join(folder, other)]
            else:
                placed[other] = it
                print(f'same recording twice, using {first}, not {other}')

    for f in files:
        path, b = os.path.join(folder, f), base[f]
        if ext[f] in MEDIA:
            continue
        if f.endswith('.transcript.md') or (b.casefold() in ours and ((ext[f] == '.txt' and from_whisper(f)) or (ext[f] == '.srt' and b.casefold() + '.vtt' in names))):
            if f.endswith('.transcript.md') and nfc(f)[:-len('.transcript.md')].casefold() not in ours:
                unused.append(os.path.join(rel, f) + ' (its .vtt or .srt is missing)')
            continue
        if ext[f] in CAPTIONS:
            if full[f]:
                placed[full[f]]['caps'].append(path)
                continue
            stems = {base[m].casefold() for m in media}
            owner = b if b.casefold() in stems else without_suffix(b)
            item(owner if owner.casefold() in stems else LANG.sub('', b))['caps'].append(path)
        elif ext[f] in TEXT:
            item(b)['texts'].append(path)
        elif ext[f] == '.pdf':
            item(b)['pdfs'].append(path)
        else:
            unused.append(os.path.join(rel, f))
    return list(items.values())


def ranked_captions(caps, stem):
    def rank(p):
        b = os.path.splitext(nfc(os.path.basename(p)))[0]
        return (b.casefold() != stem.casefold(), not re.search(r'\.en(g|glish|-.*)?$', b, re.I), b)
    return sorted(caps, key=rank)


def match_known(items, lessons):
    """Pair each item with the lesson it already is, surest signs first, so numbers never change hands."""
    free = {id(r): r for r in lessons}

    def pair(test):
        for it in items:
            if it['old'] is None:
                hits = [r for r in free.values() if test(it, r)]
                if hits:
                    name = os.path.basename(it['main'])
                    it['old'] = next((r for r in hits if os.path.basename(r.get('sourcePath') or '') == name), hits[0])
                    del free[id(it['old'])]

    def same_place(it, r):
        return (r.get('sourceKey') or '').casefold() == it['key'].casefold() or (r.get('sourcePath') or '').casefold() == it['main'].casefold()

    def same_file(it, r):
        return r.get('sourcePrint') == it['print']

    def shares_file(it, r):
        return bool(set(it['prints'].values()) & set((r.get('sourcePrints') or {}).values()))

    def compatible(it, r):
        """Not something else under a reused name. A re-encoded recording, or one deleted since, is still the same."""
        if it['media'] and r.get('mediaPath'):
            return abs((r.get('durationSeconds') or 0) - (it['secs'] or 0)) <= SAME_LENGTH
        return not r.get('mediaPath') or shares_file(it, r)

    pair(lambda it, r: it['yt'] and r.get('youtubeId') == it['yt'])
    pair(lambda it, r: same_place(it, r) and same_file(it, r))
    pair(same_file)
    pair(lambda it, r: same_place(it, r) and compatible(it, r) and not (it['yt'] and r.get('youtubeId')))
    pair(lambda it, r: not it['media'] and shares_file(it, r) and not os.path.exists(r.get('sourcePath') or ''))  # its video was deleted
    for it in items:
        old = it['old']
        if old is None:
            for r in free.values():
                if same_place(it, r):
                    print(f"{os.path.basename(it['main'])} is not what lesson {r['n']:02d} was made from; adding it as a new lesson")
                    r['sourceKey'] = r['sourcePath'] = None
                    r['mediaPath'] = None if it['media'] else r.get('mediaPath')
            continue
        seen = set((old.get('sourcePrints') or {}).values())
        fresh = [name for name, p in it['prints'].items() if p not in seen and not (old.get('mediaPath') and name.lower().endswith(MEDIA))]
        if fresh:
            print(f"lesson {old['n']:02d} has new or changed material: {', '.join(fresh)}. If its notes are written, update and check them")


def add_handout(path, folder, current):
    """Copy a PDF into the lesson. If it is one that was renamed, rename the copy with everything made from it."""
    dest = os.path.join(folder, os.path.basename(path))
    for name in os.listdir(folder):
        there = os.path.join(folder, name)
        if name.lower().endswith('.pdf') and name not in current and not os.path.exists(dest) and fingerprint(there) == fingerprint(path):
            for end in ('.extracted.txt', '.pages'):
                if os.path.exists(os.path.splitext(there)[0] + end):
                    os.rename(os.path.splitext(there)[0] + end, os.path.splitext(dest)[0] + end)
            os.rename(there, dest)
    shutil.copyfile(path, dest + '.part')
    replace_handout(dest + '.part', dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--out', required=True, help="the knowledge base's source/raw folder")
    ap.add_argument('--course', help='name for this set (default: the folder name)')
    ap.add_argument('--links', help='TSV: file name without extension, URL, optional title')
    a = ap.parse_args()
    src, out = os.path.realpath(a.folder), os.path.realpath(a.out)
    if not os.path.isdir(src):
        sys.exit(f'not a folder: {src}')
    kb = os.path.dirname(os.path.dirname(out)) if out.endswith(os.path.join('source', 'raw')) else out
    if src == kb or src.startswith(kb + os.sep):
        sys.exit('the files are inside the knowledge base itself; give the knowledge base its own folder')
    links = {}
    if a.links:
        for line in read_text(a.links).splitlines():
            if line.strip():
                parts = [nfc(p.strip()) for p in line.split('\t')]
                if parts[0].casefold() in links:
                    print(f'twice in the links file, using the last: {parts[0]}')
                links[parts[0].casefold()] = parts

    man = load_manifest(out)
    lessons, used_links = man['lessons'], {}
    items, unused = collect(src, kb, {(r.get('mediaPath') or '').casefold() for r in lessons})
    if not items:
        sys.exit(f'no media, caption, PDF or text files in {src}' + (f'; it has: {", ".join(unused[:20])}' if unused else ''))
    items.sort(key=lambda it: (natural(it['rel']), natural(it['stem'])))
    for it in items:
        it['main'] = (it['media'] or it['pdfs'] or it['texts'] or it['caps'])[0]
        it['prints'] = {os.path.basename(p): fingerprint(p) for k in ('media', 'pdfs', 'texts', 'caps') for p in it[k]}
        it['print'], it['secs'] = it['prints'][os.path.basename(it['main'])], duration(it['media'][0]) if it['media'] else None
        it['key'], it['yt'] = os.path.join(src, it['rel'], it['stem']), youtube_id(it['stem'])
        it['old'] = None
    match_known(items, lessons)

    for it in items:
        stem, media, texts, pdfs, main_file, yt, old = (it[k] for k in ('stem', 'media', 'texts', 'pdfs', 'main', 'yt', 'old'))
        was = old or {}
        name = next((k for k in (f"{it['rel']}/{stem}".casefold(), stem.casefold()) if k in links), None)
        link = (links[name][1:] if name else []) + [''] * 3
        if name:
            used_links.setdefault(name, []).append(main_file)
        if old:
            n, slug, title = old['n'], old['slug'], old['title']
        else:
            title = link[1] or title_of(os.path.splitext(stem)[0] if stem.lower().endswith(MEDIA) else stem)
            n = next_number(lessons)
            slug = f"{n:02d}-{slugify(title) or 'untitled'}"
        url = clean_url(link[0]) or (f'https://www.youtube.com/watch?v={yt}' if yt else '') or was.get('url', '')
        d = os.path.join(out, 'lessons', slug)
        os.makedirs(os.path.join(d, 'attachments') if pdfs else d, exist_ok=True)
        for p in pdfs:
            add_handout(p, os.path.join(d, 'attachments'), [os.path.basename(x) for x in pdfs])
        if texts:
            write_text(os.path.join(d, 'lesson-text.md'), f"# {title}\n\nSource: {url or os.path.basename(texts[0])}\n\n" + '\n\n'.join(read_text(t) for t in texts))
        # What was deleted from the folder since the last run, such as a transcribed video, stays on record.
        attached = {x['filename']: x for x in was.get('attachments') or [] if not pdfs or os.path.exists(os.path.join(d, 'attachments', x['filename']))}
        attached.update({os.path.basename(p): {'filename': os.path.basename(p), 'contentType': 'application/pdf', 'bytes': os.path.getsize(p)} for p in pdfs})
        kept = was if was.get('mediaPath') and not media else {}
        rec = {
            'n': n, 'slug': slug, 'title': title, 'course': a.course or was.get('course') or os.path.basename(src),
            'chapter': was['chapter'] if old else link[2] or it['rel'].replace(os.sep, ' / '), 'url': url,
            'durationSeconds': it['secs'] if media else was.get('durationSeconds'), 'createdAt': was.get('createdAt') or date_of(stem, main_file),
            'hasCaptionTrack': was.get('hasCaptionTrack', False), 'hasText': bool(texts) or was.get('hasText', False),
            'attachments': list(attached.values()), 'sourceKey': it['key'], 'sourcePath': kept.get('sourcePath') or main_file,
            'sourcePrints': {**(kept.get('sourcePrints') or {}), **it['prints']},
            'sourcePrint': kept.get('sourcePrint') or it['print'], 'mediaPath': kept.get('mediaPath') or (media[0] if media else None), 'youtubeId': yt or was.get('youtubeId'),
        }
        rec.update({k: v for k, v in was.items() if k not in rec})
        ranked = ranked_captions(it['caps'], stem)
        good = next((c for c in ranked if parse_cues(read_text(c))), None)
        for c in ranked[:ranked.index(good) if good else None]:
            print(f'no captions could be read from {os.path.basename(c)}' + ('; the recording will be transcribed instead' if media and not good else ''))
        if ranked and not good:
            store_captions(d, '.srt', '', title, url, '')  # removes a transcript with nothing in it
            rec['hasCaptionTrack'] = False
        if good:
            if len(ranked) > 1:
                print(f'{len(ranked)} caption files for "{stem}", using {os.path.basename(good)}')
            made = 'local speech-to-text. Machine transcript with no speaker labels: names and numbers may be mis-heard.' \
                if it['ours'] else 'the caption file supplied with it.'
            rec['transcriptWords'] = store_captions(d, os.path.splitext(good)[1].lower(), read_text(good), title, url or os.path.basename(main_file), made)
            rec['hasCaptionTrack'] = True
        write_text(os.path.join(d, 'lesson.json'), json.dumps(rec, indent=1, ensure_ascii=False))
        if old:
            lessons[next(i for i, r in enumerate(lessons) if r is old)] = rec
        else:
            lessons.append(rec)

    man['fetchedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    save_manifest(out, man)
    todo = sum(1 for r in lessons if (r.get('mediaPath') or r.get('durationSeconds')) and not os.path.exists(os.path.join(out, 'lessons', r['slug'], 'transcript.md')))
    print(f"{len(lessons)} lessons in {out}; {todo} to transcribe; {sum(len(r.get('attachments') or []) for r in lessons)} attachments")
    if unused:
        print(f"NOT USED, {len(unused)} files of a kind this cannot read: " + ', '.join(unused[:40]) + (' …' if len(unused) > 40 else ''))
    for name, parts in links.items():
        if name not in used_links:
            print(f'no file matches this name in the links file: {parts[0]}')
        elif len(used_links[name]) > 1:
            print(f'"{parts[0]}" in the links file matches {len(used_links[name])} files, and all got the same link; write "Subfolder/{parts[0]}" instead')


if __name__ == '__main__':
    main()
