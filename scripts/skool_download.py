#!/usr/bin/env python3
"""Download Skool classroom videos (Loom-hosted or Skool-native) using your own Chrome login.

    python3 skool_download.py --list lessons.list --classroom https://www.skool.com/<group>/classroom/<courseId> \
        --out DIR [--profile "Profile 1"] [--captions] [--only slug ...]

lessons.list, one per line:   slug|title|<Loom share URL or Skool module id (the ?md= value)>
Each slug must be different. Leave the last field empty for a lesson without a video. Each lesson gets a number the first time it is
seen and keeps it, so new lessons can be added anywhere in the list. The script prints the names; save a
lesson's text and PDFs under the same name.
Output: OUT/NN-slug.mp4 (and NN-slug.<lang>.srt with --captions, where the stream has a caption track).
Then: python3 ingest_local.py OUT --out REPO/source/raw

Loom entries go straight to yt-dlp. Skool-native entries need your session: yt-dlp exports the cookies
of the Chrome profile named by --profile to a temporary file, the script keeps only the skool.com ones,
in memory, and the file is deleted at once. Works only for lessons your account can open.
"""
import argparse
import http.cookiejar
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import urllib.request

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36'

VIDEO = ('.mp4', '.webm', '.mkv', '.mov')


def redact(s):
    return re.sub(r"token=[^\s&\"']+", 'token=REDACTED', s or '')


def skool_opener(profile, group):
    """A URL opener holding only this Chrome profile's skool.com cookies."""
    with tempfile.TemporaryDirectory(prefix='course-to-kb-') as tmp:  # mode 0700
        ck = os.path.join(tmp, 'cookies.txt')
        p = subprocess.run(['yt-dlp', '-q', '--no-warnings', '--cookies-from-browser', f'chrome:{profile}', '--cookies', ck,
                            '--skip-download', f'https://www.skool.com/{group}'], capture_output=True, text=True)
        if not os.path.exists(ck):
            sys.exit('could not read Chrome cookies: ' + redact(p.stderr)[-300:])
        exported = http.cookiejar.MozillaCookieJar(ck)
        exported.load(ignore_discard=True, ignore_expires=True)
    jar = http.cookiejar.CookieJar()
    for c in exported:
        if c.domain == 'skool.com' or c.domain.endswith('.skool.com'):
            if c.expires == 0:  # yt-dlp writes session cookies this way; Python would treat them as expired
                c.expires, c.discard = None, True
            jar.set_cookie(c)
    print('skool cookies:', len(jar), flush=True)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [('User-Agent', UA)]
    return opener


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--list', required=True)
    ap.add_argument('--classroom', required=True, help='classroom URL without ?md=')
    ap.add_argument('--out', required=True)
    ap.add_argument('--profile', default='Default', help='Chrome profile folder name holding the Skool login')
    ap.add_argument('--captions', action='store_true', help='also save the stream\'s caption track as .srt')
    ap.add_argument('--only', nargs='*', default=[], help='slugs to do (default all)')
    ap.add_argument('--quality', default='bv*+ba/b', help='yt-dlp format; e.g. "bv*[height<=720]+ba/b" to save space')
    a = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so the cookie file is removed if we are stopped
    os.makedirs(a.out, exist_ok=True)
    rows = []
    for line in open(a.list, encoding='utf-8'):
        if line.strip() and not line.startswith('#'):
            parts = line.strip().split('|')  # the title may itself contain "|"
            if len(parts) < 3 or not re.match(r'[A-Za-z0-9_-]+$', parts[0].strip()):
                sys.exit(f'not "slug|title|link or id": {line.strip()}')
            rows.append((parts[0].strip(), parts[-1].strip()))
    slugs = [r[0] for r in rows]
    twice = sorted({s for s in slugs if slugs.count(s) > 1})
    if twice:
        sys.exit('each slug can be used only once: ' + ', '.join(twice))
    npath = os.path.join(a.out, '.numbers.json')
    numbers = json.load(open(npath)) if os.path.exists(npath) else {}
    for slug, _ in rows:
        numbers.setdefault(slug, max(numbers.values(), default=0) + 1)
    with open(npath, 'w') as f:
        json.dump(numbers, f, indent=1)
    group = a.classroom.split('skool.com/')[1].split('/')[0]
    opener = None
    failed = 0
    caps = ['--write-subs', '--sub-langs', 'all', '--convert-subs', 'srt'] if a.captions else []
    for slug, ref in rows:
        if a.only and slug not in a.only:
            continue
        name = f'{numbers[slug]:02d}-{slug}'
        base = os.path.join(a.out, name)
        if not ref:
            print('no video ' + name, flush=True)
            continue
        if any(os.path.exists(base + e) for e in VIDEO):
            print('skip ' + name, flush=True)
            continue
        cmd = ['yt-dlp', '-q', '--no-warnings', '-f', a.quality, '--merge-output-format', 'mp4', *caps, '-o', base + '.%(ext)s']
        if ref.startswith('http'):
            cmd.append(ref)
        else:
            if opener is None:
                opener = skool_opener(a.profile, group)
            try:
                html = opener.open(f'{a.classroom}?md={ref}', timeout=60).read().decode()
                data = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S).group(1))
                v = data['props']['pageProps'].get('video')
            except Exception as e:
                print(f"FAIL {name} could not read the lesson page: {type(e).__name__} {getattr(e, 'code', getattr(e, 'reason', ''))}", flush=True)
                failed += 1
                continue
            if not v or not v.get('playbackToken'):
                print(f'FAIL {name} NO VIDEO/TOKEN (not logged in in that profile, or no Skool-hosted video)', flush=True)
                failed += 1
                continue
            cmd += ['--referer', 'https://www.skool.com/', '-N', '8', f"https://stream.mux.com/{v['playbackId']}.m3u8?token={v['playbackToken']}"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        ok = r.returncode == 0 and any(os.path.exists(base + e) for e in VIDEO)
        print(f'done {name}' if ok else f'FAIL {name} {redact(r.stderr)[-400:]}', flush=True)
        failed += not ok
    if failed:
        sys.exit(f'{failed} failed')


if __name__ == '__main__':
    main()
