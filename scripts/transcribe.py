#!/usr/bin/env python3
"""Transcribe media locally with whisper.cpp and write the standard transcript files.

    python3 transcribe.py VIDEO_OR_AUDIO... [--out DIR] [--prompt "names, terms"] [--jobs 2]
    python3 transcribe.py videos/ --out transcripts --prompt-file vocab.txt
    python3 transcribe.py "https://www.loom.com/share/<id>" --out raw/recordings/R01 --stem whisper

For each input it writes <stem>.vtt, <stem>.srt, <stem>.txt (whisper's own output) and
<stem>.transcript.md (~30-second timestamped paragraphs, which the notes agents read). Audio is
extracted to a temp folder at 16 kHz mono and deleted afterwards; the media itself is untouched.
Folders are searched with their subfolders. Captions found beside a file (Talk.srt or
Talk.en.srt for Talk.mp4) are used instead of transcribing it; --force transcribes it anyway.
To fill in every lesson of a raw folder at once, use transcribe_missing.py.

- --prompt with the vocabulary you expect (product names, people, jargon) is the biggest accuracy lever.
- --mc0 fixes whisper getting stuck prefixing every line with one speaker's name on long calls.
- Whisper invents filler over silence ("Thank you.", "Bye."); the briefs tell agents to ignore it.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raw_store import fingerprint, read_text, write_text  # noqa: E402
from vtt_tools import parse_cues, compact_transcript, words  # noqa: E402

MEDIA = ('.mp4', '.m4v', '.mov', '.mkv', '.webm', '.avi', '.wmv', '.mpg', '.mpeg',
         '.m4a', '.m4b', '.mp3', '.wav', '.aac', '.ogg', '.opus', '.flac', '.aiff', '.aif', '.wma')
lock = threading.Lock()


def log(msg):
    with lock:
        print(time.strftime('%H:%M:%S ') + msg, flush=True)


def inputs_of(args):
    for a in args:
        if a.startswith('http'):
            yield a
        elif os.path.isdir(a):
            for folder, dirs, files in os.walk(a):
                dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
                for f in sorted(files):
                    if f.lower().endswith(MEDIA) and not f.startswith('.'):
                        yield os.path.join(folder, f)
        else:
            yield a


def stem_of(src, override):
    if override:
        return override
    if src.startswith('http'):
        src = public_source(src)
        last = re.split(r'[/=]', src.rstrip('/'))[-1]
        return os.path.splitext(last)[0] or 'remote'
    return os.path.splitext(os.path.basename(src))[0]


def to_wav(src, wav):
    if src.startswith('http'):
        # 'ba/w/b' picks an audio-only rendition where one exists (Loom, YouTube); else the smallest file.
        p = subprocess.run(['yt-dlp', '--no-warnings', '-q', '-f', 'ba/w/b', '-x', '--audio-format', 'wav',
                            '--postprocessor-args', 'ffmpeg:-ar 16000 -ac 1', '-o', wav[:-4] + '.%(ext)s', src],
                           capture_output=True, text=True)
        if p.returncode != 0 or not os.path.exists(wav):
            raise RuntimeError('yt-dlp: ' + re.sub(r'https?://\S+', '<url>', p.stderr)[-300:])
    else:
        p = subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-i', src, '-vn', '-ac', '1', '-ar', '16000',
                            '-c:a', 'pcm_s16le', wav], capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError('ffmpeg: ' + p.stderr[-300:])


def public_source(src):
    """A URL without its query string: signed URLs and tokens must never reach a transcript header."""
    if not src.startswith('http'):
        return os.path.basename(src)
    m = re.match(r'https?://(?:[\w-]+\.)?youtube\.com/watch\?(?:.*&)?v=([\w-]{11})', src)
    return f'https://www.youtube.com/watch?v={m.group(1)}' if m else src.split('?')[0]


def run_whisper(wav, outbase, a):
    cmd = ['whisper-cli', '-m', a.model, '-f', wav, '-l', a.lang, '-np', '-t', str(a.threads),
           '-ovtt', '-osrt', '-otxt', '-of', outbase]
    if a.prompt:
        cmd += ['--prompt', a.prompt]
    if a.mc0:
        cmd += ['-mc', '0']
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(outbase + '.vtt'):
        raise RuntimeError('whisper: ' + p.stderr[-300:])


def outdir_of(src, a):
    return a.out or (os.path.dirname(os.path.abspath(src)) if not src.startswith('http') else '.')


def output_names(srcs, a):
    """One output name per input, the same on every run. Repeated names get their folder, type or a number added.

    OUTDIR/.names.json remembers which input has which name, and knows it again if it was moved.
    """
    if a.stem and len(srcs) == 1:
        return [a.stem]
    maps, names = {}, []
    for src in srcs:
        outdir = outdir_of(src, a)
        path = os.path.join(outdir, '.names.json')
        if path not in maps:
            maps[path] = json.loads(read_text(path)) if os.path.exists(path) else {}
    for src in srcs:
        outdir = outdir_of(src, a)
        known = maps[os.path.join(outdir, '.names.json')]
        remote = src.startswith('http')
        key = public_source(src) if remote else os.path.relpath(src, outdir)
        if key not in known:
            stem, taken = stem_of(src, None), {v['name'].lower() for v in known.values()}
            mark = None if remote else fingerprint(src)
            moved = next((k for k, v in known.items() if mark and v['print'] == mark and not os.path.exists(os.path.join(outdir, k))), None)
            if moved:
                known[key] = known.pop(moved)
                names.append(known[key]['name'])
                continue
            options = [stem]
            if not remote:
                options += [f'{stem}-{os.path.basename(os.path.dirname(os.path.abspath(src)))}', f"{stem}-{os.path.splitext(src)[1].lstrip('.')}"]
            k = 2
            while options[0].lower() in taken:
                options = options[1:] or [f'{stem}-{k}']
                k += options[0] == f'{stem}-{k}'
            known[key] = {'name': options[0], 'print': mark}
            if options[0] != stem:
                log(f'name clash: {public_source(src) if remote else src} is written as {options[0]}')
        names.append(known[key]['name'])
    for path, known in maps.items():
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        write_text(path, json.dumps(known, indent=1, ensure_ascii=False))
    return names


def supplied_captions(src):
    """Captions beside a media file: Talk.srt, Talk.en.srt or Talk.mp4.srt for Talk.mp4. English first."""
    folder, name = os.path.split(os.path.abspath(src))
    stem, found = os.path.splitext(name)[0], []
    siblings = os.listdir(folder)
    alone = sum(1 for f in siblings if f.lower().endswith(MEDIA) and os.path.splitext(f)[0].lower() == stem.lower()) == 1
    for f in siblings:
        base, ext = os.path.splitext(f)
        if ext.lower() in ('.srt', '.vtt') and not f.startswith('.'):
            m = re.fullmatch('(%s%s)(\\.[a-z][\\w-]*)?' % (re.escape(name), '|' + re.escape(stem) if alone else ''), base, re.I)
            if m and parse_cues(read_text(os.path.join(folder, f))):
                found.append((bool(m.group(2)), not re.match(r'\.en', m.group(2) or '', re.I), f))
    return os.path.join(folder, min(found)[2]) if found else None


def one(src, stem, a, tmp):
    outdir = outdir_of(src, a)
    os.makedirs(outdir, exist_ok=True)
    outbase = os.path.join(outdir, stem)
    if os.path.exists(outbase + '.transcript.md') and not a.force:
        log(f'skip      {stem} (transcript exists)')
        return True
    if not a.force:
        if os.path.exists(outbase + '.srt') or os.path.exists(outbase + '.vtt'):
            log(f'skip      {stem} (captions are already there; --force replaces them)')
            return True
        cap = None if src.startswith('http') else supplied_captions(src)
        if cap:
            if os.path.realpath(outdir) != os.path.dirname(os.path.realpath(cap)):
                shutil.copyfile(cap, outbase + os.path.splitext(cap)[1].lower())
            log(f'captions  {stem} (using {os.path.basename(cap)}, which came with it; --force transcribes it)')
            return True
    work = tempfile.mkdtemp(dir=tmp)
    wav, made = os.path.join(work, 'audio.wav'), os.path.join(work, 'whisper')
    t0 = time.time()
    try:
        to_wav(src, wav)
        t1 = time.time()
        run_whisper(wav, made, a)
        cues = parse_cues(read_text(made + '.vtt'))
        for ext in ('.vtt', '.srt', '.txt'):
            if os.path.exists(made + ext):
                if ext == '.txt' and os.path.exists(outbase + ext) and not a.force:
                    log(f'kept your own {stem}.txt')
                else:
                    shutil.move(made + ext, outbase + ext)
        model = os.path.basename(a.model).replace('ggml-', '').replace('.bin', '')
        origin = f'local speech-to-text (whisper {model}) on the audio. Machine transcript with no speaker labels: names and numbers may be mis-heard.'
        head = f"# Transcript: {a.title or stem}\n\nSource: {a.source or public_source(src)}\nMade from: {origin}\n\n"
        write_text(outbase + '.transcript.md', head + compact_transcript(cues, a.window, a.speaker_breaks))
        log(f'ok        {stem}  audio {t1 - t0:.0f}s  whisper {time.time() - t1:.0f}s  {len(cues)} cues  {words(cues)} words')
        return True
    except Exception as e:
        log(f'ERR       {stem}  {str(e)[:300]}')
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('inputs', nargs='+', help='media files, folders of media, or yt-dlp-able URLs')
    ap.add_argument('--out', help='output folder (default: next to each input)')
    ap.add_argument('--stem', help='output file stem when transcribing a single input (e.g. whisper)')
    ap.add_argument('--title', help='title for the transcript.md header (single input)')
    ap.add_argument('--source', help='source URL for the transcript.md header (single input)')
    ap.add_argument('--model', default=os.path.expanduser('~/.cache/whisper-cpp/ggml-large-v3-turbo.bin'))
    ap.add_argument('--lang', default='en')
    ap.add_argument('--prompt', default='', help='vocabulary hint: names, products, jargon, comma-separated')
    ap.add_argument('--prompt-file', help='file whose text is used as --prompt')
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--jobs', type=int, default=2, help='whisper processes in parallel (2 is right for a laptop)')
    ap.add_argument('--window', type=int, default=30, help='seconds per transcript paragraph')
    ap.add_argument('--speaker-breaks', action='store_true', help='new paragraph on whisper\'s "-" speaker marks (calls)')
    ap.add_argument('--mc0', action='store_true', help='pass -mc 0 (fixes a stuck repeated speaker prefix)')
    ap.add_argument('--force', action='store_true', help='redo inputs that already have a transcript')
    a = ap.parse_args()
    if a.prompt_file:
        a.prompt = open(a.prompt_file).read().strip()
    if not os.path.exists(a.model):
        sys.exit(f'whisper model not found: {a.model}\nsee references/whisper.md for the download command')
    for tool in ('ffmpeg', 'whisper-cli'):
        if not shutil.which(tool):
            sys.exit(f'{tool} not on PATH; run scripts/check_tools.sh')
    srcs = list(dict.fromkeys(inputs_of(a.inputs)))
    if not srcs:
        sys.exit('no video or audio files found')
    names = output_names(srcs, a)
    log(f'START {len(srcs)} inputs, {a.jobs} parallel')
    tmp = tempfile.mkdtemp(prefix='course-to-kb-audio-')
    try:
        with ThreadPoolExecutor(max_workers=a.jobs) as ex:
            results = list(ex.map(lambda job: one(*job, a, tmp), zip(srcs, names)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    failed = results.count(False)
    log(f'FINISHED, {failed} failed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
