#!/usr/bin/env python3
"""Compile a folder of transcripts into one readable <Title>-Transcripts.md (and .pdf).

    python3 build_transcripts_doc.py DIR --title "Weekly Lectures" --source "Source: recorded lectures, https://..." \
        [--entries entries.json] [--paragraph-seconds 75] [--no-pdf] [--date 2026-01-31]

DIR holds transcripts/<stem>.srt or .vtt and, optionally, videos/<stem>.* for durations. Without
--entries, every transcript is included, in the order of the folders and files it was made from, with the
subfolder and file name as its title. With --entries,
a JSON list of [stem, title, link, note?] sets order, titles and the per-item link line.

The result is one document per collection: a contents list, then per item a header (length, video
file, original link) over timestamped paragraphs. A new paragraph starts on a speaker change ("-" cue
prefix from whisper) or after --paragraph-seconds. The PDF is rendered with headless Chrome.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ingest_local import natural, title_of  # noqa: E402
from raw_store import read_text  # noqa: E402
from transcribe import MEDIA  # noqa: E402
from vtt_tools import SPEAKER, parse_cues, fmt_ts  # noqa: E402

CHROME = next((c for c in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', shutil.which('google-chrome'),
                           shutil.which('google-chrome-stable'), shutil.which('chromium'), shutil.which('chromium-browser'))
               if c and os.path.exists(c)), None)
CSS = """@page{size:letter;margin:0.8in 0.85in} body{font:10pt/1.5 -apple-system,Helvetica,Arial,sans-serif;color:#1a1a1a}
h1{font-size:20pt;margin:0 0 6px} h2{font-size:14pt;margin:0 0 4px;padding-top:4px;border-top:2px solid #222}
.meta{color:#666;font-size:9pt;margin:0 0 12px} .lead{color:#444} .note{background:#f3f3f3;padding:8px 10px;font-size:9.5pt;color:#333}
.t{font:8.5pt ui-monospace,Menlo,monospace;color:#888;margin-right:6px} p{margin:0 0 7px} section{break-before:page} code{font-size:9pt} li{margin:2px 0}"""


def duration(path):
    try:
        s = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]))
        return fmt_ts(s, s >= 3600)
    except Exception:
        return None


def paragraphs(cues, secs):
    out, cur, start = [], [], None
    for t, txt in cues:
        txt = re.sub(r'\s+', ' ', txt)
        if cur and (SPEAKER.match(txt) or t - start > secs):
            out.append((start, ' '.join(cur)))
            cur = []
        if not cur:
            start = t
        cur.append(SPEAKER.sub('', txt, count=1).strip() if not cur and SPEAKER.match(txt) else txt)
    if cur:
        out.append((start, ' '.join(cur)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir')
    ap.add_argument('--title', required=True, help='collection title, e.g. "Weekly Lectures"')
    ap.add_argument('--source', required=True, help='one sentence: where this comes from, who presents')
    ap.add_argument('--entries', help='JSON: [[stem, title, link, note?], …]')
    ap.add_argument('--date', default=None, help='transcription date for the header (default: today)')
    ap.add_argument('--model-name', help='e.g. "Whisper large-v3-turbo", if all of it was transcribed locally')
    ap.add_argument('--paragraph-seconds', type=int, default=75)
    ap.add_argument('--notes', default='', help='extra sentence(s) for the header, e.g. known gaps')
    ap.add_argument('--no-pdf', action='store_true')
    ap.add_argument('--out-name', help='file stem (default: <Title>-Transcripts)')
    a = ap.parse_args()
    d = a.dir.rstrip('/')
    date = a.date or __import__('datetime').date.today().isoformat()

    folder = os.path.join(d, 'transcripts')
    npath, origin = os.path.join(folder, '.names.json'), {}  # transcribe.py's record of what each transcript was made from
    if os.path.exists(npath):
        for key, v in json.loads(read_text(npath)).items():
            origin[v['name']] = key if key.startswith('http') else os.path.normpath(os.path.join(os.path.abspath(folder), key))
    if a.entries:
        entries = json.load(open(a.entries))
    else:
        stems = {os.path.splitext(f)[0] for f in (os.listdir(folder) if os.path.isdir(folder) else []) if f.lower().endswith(('.srt', '.vtt'))}
        local = {s: p for s, p in origin.items() if s in stems and not p.startswith('http')}
        top = os.path.commonpath([os.path.dirname(p) for p in local.values()]) if local else ''

        def place(stem):
            part = os.path.relpath(os.path.dirname(local[stem]), top) if stem in local else '.'
            return '' if part == '.' else part.replace(os.sep, ' / '), os.path.splitext(os.path.basename(local.get(stem, stem + '.')))[0]
        entries = [[s, ': '.join(x for x in (place(s)[0], title_of(place(s)[1])) if x), ''] for s in sorted(stems, key=lambda s: [natural(x) for x in place(s)])]
    if not entries:
        sys.exit(f'no transcripts in {d}/transcripts/')

    fname = a.out_name or (re.sub(r'[\W_]+', '-', a.title).strip('-') + '-Transcripts')
    made = ((f'Transcribed locally with {a.model_name}, {date}. ' if a.model_name else f'Compiled from machine transcripts or supplied captions, {date}. ') + ('Each paragraph is stamped with its start time; a new paragraph '
            'usually means a new speaker, but speakers are not identified. Names may be mis-heard; everything is verbatim speech, '
            'so expect filler and the odd garbled phrase. Timestamped cue files are in `transcripts/`.'))
    md = [f'# {a.title}: Transcripts', '', a.source, '', made]
    if a.notes:
        md += ['', a.notes]
    md += ['', '## Contents', '']
    body, sections, toc = [], [], []
    total_words = 0
    vdir = os.path.join(d, 'videos')
    videos = {os.path.splitext(v)[0]: os.path.join(vdir, v) for v in (os.listdir(vdir) if os.path.isdir(vdir) else []) if v.lower().endswith(MEDIA)}
    for i, e in enumerate(entries, 1):
        stem, title, link = e[0], e[1], (e[2] if len(e) > 2 else '')
        note = e[3] if len(e) > 3 else None
        cap = next((p for p in (os.path.join(d, 'transcripts', stem + ext) for ext in ('.srt', '.vtt')) if os.path.exists(p)), None)
        if not cap:
            print('missing transcript for', stem, file=sys.stderr)
            continue
        cues = parse_cues(read_text(cap))
        paras = paragraphs(cues, a.paragraph_seconds)
        total_words += sum(len(p.split()) for _, p in paras)
        video = videos.get(stem)
        media = video or origin.get(stem, '')
        dur = (duration(media) if os.path.exists(media) else None) or (fmt_ts(cues[-1][0], cues[-1][0] >= 3600) if cues else '?')
        long = bool(cues) and cues[-1][0] >= 3600
        md.append(f'{i}. {title} ({dur})')
        toc.append(f'<li>{html.escape(title)} <span class=meta>({dur})</span></li>')
        meta = f'Length: {dur}' + (f' · Video file: `videos/{os.path.basename(video)}`' if video else '') + (f' · {link}' if link else '')
        body += ['', f'## {i}. {title}', '', meta, '']
        nh = ''
        if note:
            body += [f'> {note}', '']
            nh = f'<p class="note">{html.escape(note)}</p>'
        for t, p in paras:
            body += [f'**[{fmt_ts(t, long)}]** {p}', '']
        sections.append(f'<section><h2>{i}. {html.escape(title)}</h2><p class="meta">{html.escape(meta.replace("`", ""))}</p>{nh}'
                        + ''.join(f'<p><span class="t">{fmt_ts(t, long)}</span> {html.escape(p)}</p>' for t, p in paras) + '</section>')
    out_md = os.path.join(d, fname + '.md')
    open(out_md, 'w').write('\n'.join(md + body).rstrip() + '\n')
    print(f'wrote {out_md}  ({len(entries)} items, {total_words} words)')
    if a.no_pdf:
        return
    if not CHROME:
        print('Chrome not found; skipped PDF', file=sys.stderr)
        return
    page = (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(a.title)} Transcripts</title><style>{CSS}</style></head><body>'
                       f'<h1>{html.escape(a.title)}: Transcripts</h1><p class="lead">{html.escape(a.source)}</p><p class="lead">{html.escape(made)}</p>'
                       + (f'<p class="lead">{html.escape(a.notes)}</p>' if a.notes else '') + f'<ol>{"".join(toc)}</ol>{"".join(sections)}</body></html>')
    out_pdf = os.path.join(d, fname + '.pdf')
    if os.path.exists(out_pdf):
        os.remove(out_pdf)
    with tempfile.TemporaryDirectory(prefix='course-to-kb-') as tmp:
        h = os.path.join(tmp, 'doc.html')
        with open(h, 'w', encoding='utf-8') as f:
            f.write(page)
        subprocess.run([CHROME, '--headless', '--disable-gpu', '--no-pdf-header-footer', f'--print-to-pdf={out_pdf}', f'file://{h}'], capture_output=True)
    if not os.path.exists(out_pdf):
        sys.exit('Chrome did not make the PDF; the Markdown file is complete')
    try:
        import pypdf
        r = pypdf.PdfReader(out_pdf)
        print(f'wrote {out_pdf}  ({len(r.pages)} pages; verified by text extraction only, not visually)')
    except Exception as e:
        print(f'wrote {out_pdf} (could not verify with pypdf: {e})')


if __name__ == '__main__':
    main()
