#!/bin/bash
# YouTube playlist, channel or single video -> local videos, ready for ingest_local.py.
#   bash yt_playlist.sh list URL
#   bash yt_playlist.sh download URL OUTDIR [--reverse] [--profile "Profile 1"]
#
# Files are numbered in the order YouTube lists them. Look at the `list` output first: for a list that
# starts with the newest video, such as a channel, add --reverse to number from the oldest.
# --profile: for videos that need a login; reads the cookies of that Chrome profile.
# Run it again to fetch only what is new. 720p keeps files small.
usage() { echo "usage: yt_playlist.sh list URL | download URL OUTDIR [--reverse] [--profile CHROME_PROFILE]"; exit 1; }
cmd=$1; url=$2
[ -n "$url" ] || usage
case "$cmd" in
  list)
    yt-dlp --flat-playlist --no-warnings --print "%(playlist_index)s ||| %(upload_date)s ||| %(duration)s ||| %(title)s ||| %(id)s" "$url" ;;
  download)
    out=$3; [ -n "$out" ] || usage
    shift 3
    number="%(playlist_index)02d"; extra=()
    while [ $# -gt 0 ]; do
      case "$1" in
        --reverse) number="%(playlist_autonumber)02d"; extra+=(--playlist-reverse); shift ;;
        --profile) [ -n "$2" ] || usage; extra+=(--cookies-from-browser "chrome:$2"); shift 2 ;;
        *) usage ;;
      esac
    done
    mkdir -p "$out/videos/meta"
    yt-dlp --no-warnings -q -N 4 -f "bv*[height<=720]+ba/b[height<=720]/b" --merge-output-format mp4 \
      --download-archive "$out/videos/meta/.downloaded" --no-write-playlist-metafiles \
      -o "videos/$number-%(upload_date)s-%(title).60B [%(id)s].%(ext)s" \
      --write-info-json -o "infojson:videos/meta/%(id)s" "${extra[@]}" -P "$out" "$url"
    status=$?
    find "$out/videos" -maxdepth 1 -type f ! -name '.*' ! -name '*.part' | wc -l | xargs echo "videos in the folder:"
    [ $status -eq 0 ] || echo "SOME VIDEOS COULD NOT BE DOWNLOADED (private, deleted or needing a login; see above)"
    echo "next: python3 ingest_local.py \"$out/videos\" --out KB/source/raw"
    exit $status ;;
  *) usage ;;
esac
