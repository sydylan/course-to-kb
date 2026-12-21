#!/usr/bin/env python3
"""Loom recordings -> manifest, audio, local whisper transcript, one raw folder per recording.

    python3 loom_pipeline.py --ids ids.txt --out KB/source/raw/recordings --manifest-only
    python3 loom_pipeline.py --ids ids.txt --out KB/source/raw/recordings [--prompt "names, terms"] [--lang en] [--video]

ids.txt: one Loom share link per line, optionally followed by a tab and a title to use instead of the
Loom one, for example when that names a private person. Titles are fixed once a recording has been transcribed or its video kept.

Output per recording: OUT/Rnn-YYYY-MM-DD-title/{recording.json, whisper.vtt/.srt/.txt, transcript.md}
plus OUT/manifest.json and OUT/recordings.tsv. Numbered by upload date. Run it again with more links and
known recordings keep their numbers; new ones are added at the end. Only audio is pulled, and it is
deleted after transcription; --video keeps the mp4 too.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raw_store import next_number, read_text, write_text  # noqa: E402
from vtt_tools import parse_cues, compact_transcript, slugify, words  # noqa: E402


def loom_id(s):
    m = re.search(r'([0-9a-f]{32})', s)
    return m.group(1) if m else None


def hide_urls(text):
    return re.sub(r'https?://\S+', '<url>', text.strip())[-200:]


def details(lid):
    """Title, owner, date and length. The rest of yt-dlp's answer holds signed links, so it is not kept."""
    p = subprocess.run(['yt-dlp', '-J', '--no-warnings', f'https://www.loom.com/share/{lid}'], capture_output=True, text=True)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        print(f'  could not read {lid}: {hide_urls(p.stderr)}', flush=True)
        return None
    date = d.get('upload_date')
    return {'id': lid, 'title': d.get('title') or 'Untitled', 'owner': d.get('uploader'), 'duration': d.get('duration'),
            'date': f'{date[:4]}-{date[4:6]}-{date[6:]}' if date else None, 'url': f'https://www.loom.com/share/{lid}'}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ids', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--model', default=os.path.expanduser('~/.cache/whisper-cpp/ggml-large-v3-turbo.bin'))
    ap.add_argument('--prompt', default='')
    ap.add_argument('--lang', default='en', help='spoken language, or auto')
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--downloads', type=int, default=4, help='parallel downloads')
    ap.add_argument('--video', action='store_true', help='keep the mp4 as well')
    ap.add_argument('--manifest-only', action='store_true', help='only list the recordings')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    wanted = {}
    for line in read_text(a.ids).splitlines():
        if loom_id(line):
            wanted[loom_id(line)] = line.split('\t')[1].strip() if '\t' in line else ''
    mpath = os.path.join(a.out, 'manifest.json')
    man = json.loads(read_text(mpath)) if os.path.exists(mpath) else {'recordings': []}
    recs = man['recordings']
    # Until a recording has its own folder nothing refers to its number, so a listing can still be redone.
    settled = [r for r in recs if os.path.isdir(os.path.join(a.out, r['slug']))]
    pending = [r for r in recs if r not in settled and (r['id'] in wanted or r.get('tried'))]
    have = {r['id'] for r in settled}
    known = {r['id']: r for r in pending}
    ids = [r['id'] for r in pending] + [i for i in wanted if i not in known and i not in have]
    with ThreadPoolExecutor(max_workers=a.downloads) as ex:
        found = list(ex.map(lambda i: known.get(i) or details(i), ids))
    unread = found.count(None)
    new = sorted((r for r in found if r), key=lambda r: (r['date'] or '', r['title']))
    n = next_number(settled)
    for r in new:
        r['title'] = wanted.get(r['id']) or r['title']
        short = re.sub(r'loom message\s*-\s*\d+ \w+ \d{4}', 'loom message', r['title'], flags=re.I)
        r['n'] = n
        r['slug'] = f"R{n:02d}-{r['date'] or 'undated'}-{slugify(short, 48) or 'untitled'}"
        n += 1
        r['tried'] = r.get('tried') or not a.manifest_only  # one that fails stays listed until it works
    man['recordings'] = recs = settled + new
    man['fetchedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    write_text(mpath, json.dumps(man, indent=1, ensure_ascii=False))
    rows = ['n\tslug\ttitle\towner\tdate\tminutes\turl']
    for r in recs:
        rows.append('\t'.join(re.sub(r'\s+', ' ', str(c)) for c in (f"R{r['n']:02d}", r['slug'], r['title'], r['owner'] or '', r['date'] or '',
                                                                   round((r['duration'] or 0) / 60), r['url'])))
    write_text(os.path.join(a.out, 'recordings.tsv'), '\n'.join(rows) + '\n')
    print('\n'.join(rows))
    print(f"{len(recs)} recordings, {sum((r['duration'] or 0) for r in recs) / 3600:.1f} hours")
    failed = 0
    if not a.manifest_only:
        failed = transcribe_all(recs, a)
    if unread:
        print(f'{unread} LINKS COULD NOT BE READ (private, deleted or a network problem); run this again to retry')
    if failed:
        print(f'{failed} RECORDINGS FAILED; run this again to retry. To give up on one, delete it from {mpath}')
    sys.exit(1 if unread or failed else 0)


def transcribe_all(recs, a):
    """Download and transcribe what is not done yet. Returns the number of failures."""
    model = os.path.basename(a.model).replace('ggml-', '').replace('.bin', '')

    def save(r):
        """The folder is made only once there is something to keep, because it fixes the number and title."""
        d = os.path.join(a.out, r['slug'])
        os.makedirs(d, exist_ok=True)
        write_text(os.path.join(d, 'recording.json'), json.dumps(r, indent=1, ensure_ascii=False))
        return d

    def fetch(r, tmp):
        """The path of a wav to transcribe, '' if there is nothing left to do, None on failure."""
        d = os.path.join(a.out, r['slug'])
        video, wav = os.path.join(d, 'video.mp4'), os.path.join(tmp, r['id'] + '.wav')
        if a.video and not os.path.exists(video):
            part = os.path.join(tmp, r['id'] + '.mp4')
            p = subprocess.run(['yt-dlp', '--no-warnings', '-q', '-f', 'bv*+ba/b', '--merge-output-format', 'mp4', '-o', part, r['url']],
                               capture_output=True, text=True)
            if not os.path.exists(part):
                print(f"  video ERR {r['slug']} {hide_urls(p.stderr)}", flush=True)
                return None
            save(r)
            shutil.move(part, video)
        if os.path.exists(os.path.join(d, 'transcript.md')):
            return ''
        if os.path.exists(video):
            cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-i', video, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', wav]
        else:
            cmd = ['yt-dlp', '--no-warnings', '-q', '-f', 'ba/w/b', '-x', '--audio-format', 'wav', '--postprocessor-args', 'ffmpeg:-ar 16000 -ac 1',
                   '-o', wav[:-4] + '.%(ext)s', r['url']]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if not os.path.exists(wav):
            print(f"  audio ERR {r['slug']} {hide_urls(p.stderr)}", flush=True)
            return None
        return wav

    failed = 0
    with tempfile.TemporaryDirectory(prefix='course-to-kb-') as tmp, ThreadPoolExecutor(max_workers=a.downloads) as ex:
        for r, wav in zip(recs, ex.map(lambda r: fetch(r, tmp), recs)):
            if not wav:
                failed += wav is None
                continue
            t0, made = time.time(), os.path.join(tmp, r['id'] + '-whisper')
            cmd = ['whisper-cli', '-m', a.model, '-f', wav, '-l', a.lang, '-ovtt', '-osrt', '-otxt', '-of', made, '-np', '-t', str(a.threads)]
            p = subprocess.run(cmd + (['--prompt', a.prompt] if a.prompt else []), capture_output=True, text=True)
            os.remove(wav)
            if p.returncode != 0 or not os.path.exists(made + '.vtt'):
                print(f"  whisper ERR {r['slug']} {p.stderr[-200:]}", flush=True)
                failed += 1
                continue
            d = save(r)
            for ext in ('.vtt', '.srt', '.txt'):
                if os.path.exists(made + ext):
                    shutil.move(made + ext, os.path.join(d, 'whisper' + ext))
            cues = parse_cues(read_text(os.path.join(d, 'whisper.vtt')))
            write_text(os.path.join(d, 'transcript.md'),
                       f"# Transcript: {r['title']}\n\nSource: {r['url']}\nUploaded: {r['date']} · Length: {(r['duration'] or 0) / 60:.0f} min\n"
                       f"Made from: local speech-to-text (whisper {model}) on the audio. Machine transcript with no speaker labels: "
                       "names and numbers may be mis-heard.\n\n" + compact_transcript(cues))
            print(f"  ok {r['slug']} whisper {time.time() - t0:.0f}s words {words(cues)}", flush=True)
    print('FINISHED')
    return failed


if __name__ == '__main__':
    main()
