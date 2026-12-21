"""Shared helpers for the collectors: reading text safely, stable lesson numbers, and URLs without secrets."""
import hashlib
import json
import os
import re
import shutil
import sys
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vtt_tools import parse_cues, transcript_md, words  # noqa: E402

SECRET = re.compile(r'(pwd|passcode|password|(\w+[_-])?token|auth|signature|sig|key-pair-id|policy|expires|googleaccessid|x-(amz|goog)-.*)$', re.I)


def read_text(path):
    """Decode UTF-8, UTF-16 (Windows exports) or, failing both, Windows-1252 (many older .srt files)."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16', 'replace')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1252', 'replace')


def write_text(path, text):
    """Write through a temporary file, so an interrupted run never leaves half a file."""
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(path + '.tmp', path)


def clean_url(url):
    """A web link without passwords, tokens or signatures; '' for anything that is not a web link."""
    url = (url or '').strip()
    if not re.match(r'https?://[^/?#\[\]]+([/?#]|$)', url, re.I):  # also turns away "https://[yourdomain].com"
        return ''
    p = urlsplit(url)

    def public(params):
        return '&'.join(x for x in params.split('&') if x and not ('=' in x and SECRET.match(x.split('=')[0])))
    return urlunsplit((p.scheme, p.netloc.split('@')[-1], p.path, public(p.query), public(p.fragment)))


def fingerprint(path):
    """Identifies a file by its content: size plus the first and last megabyte, so large videos are quick."""
    size = os.path.getsize(path)
    h = hashlib.sha1(str(size).encode())
    with open(path, 'rb') as f:
        h.update(f.read(1 << 20))
        if size > 1 << 20:
            f.seek(max(1 << 20, size - (1 << 20)))
            h.update(f.read())
    return h.hexdigest()


def replace_handout(new, dest):
    """Move a file into place. If it replaces a different one, drop the text and images made from the old one."""
    if os.path.exists(dest) and fingerprint(new) != fingerprint(dest):
        stem = os.path.splitext(dest)[0]
        if os.path.exists(stem + '.extracted.txt'):
            os.remove(stem + '.extracted.txt')
        shutil.rmtree(stem + '.pages', ignore_errors=True)
    os.replace(new, dest)


def youtube_id(stem):
    """The id in a yt-dlp file name such as "Title [jNQXAC9IVRw]", else None.

    An id encodes 64 bits in 11 characters, so the last one is always from this set. That, and wanting
    something no plain word has, keeps "[walkthrough]" from being taken for a video.
    """
    m = re.search(r'\[([\w-]{10}[AEIMQUYcgkosw048])\]$', stem, re.A)
    if m and (re.search(r'[\d_-]', m.group(1)) or not (m.group(1).islower() or m.group(1).isupper() or m.group(1).istitle())):
        return m.group(1)
    return None


def load_manifest(raw):
    path = os.path.join(raw, 'manifest.json')
    return json.loads(read_text(path)) if os.path.exists(path) else {'lessons': []}


def next_number(lessons):
    return max((r['n'] for r in lessons), default=0) + 1


def save_manifest(raw, man):
    man['lessons'].sort(key=lambda r: r['n'])
    os.makedirs(raw, exist_ok=True)
    write_text(os.path.join(raw, 'manifest.json'), json.dumps(man, indent=1, ensure_ascii=False))
    rows = ['n\tslug\ttitle\tcourse\tchapter\tminutes\tpublished\tcaptions\ttext\tattachments']
    for r in man['lessons']:
        cc = 'cc' if r.get('hasCaptionTrack') else ('none' if r.get('durationSeconds') or r.get('mediaPath') else '-')
        cells = (f"{r['n']:02d}", r['slug'], r['title'], r.get('course') or '', r.get('chapter') or '', round((r.get('durationSeconds') or 0) / 60),
                 r.get('createdAt') or '', cc, 'text' if r.get('hasText') else '-', len(r.get('attachments') or []))
        rows.append('\t'.join(re.sub(r'\s+', ' ', str(c)) for c in cells))
    write_text(os.path.join(raw, 'lessons.tsv'), '\n'.join(rows) + '\n')


def store_captions(folder, ext, text, title, source, made_from):
    """Save a caption file and its transcript.md. Returns the word count, or 0 if it holds no captions.

    A transcript that already exists is replaced only when the captions themselves changed: it may have
    been redone or repaired since.
    """
    cues = parse_cues(text)
    transcript = os.path.join(folder, 'transcript.md')
    if not cues:
        if os.path.exists(transcript) and not os.path.exists(os.path.join(folder, 'whisper.vtt')) and not re.search(r'^\[\d', read_text(transcript), re.M):
            os.remove(transcript)
        return 0
    stored = os.path.join(folder, 'captions' + ext)
    same = os.path.exists(stored) and read_text(stored) == text
    if not (same and os.path.exists(transcript)):
        write_text(stored, text)
        write_text(transcript, transcript_md(title, source, made_from, cues))
    return words(cues)
