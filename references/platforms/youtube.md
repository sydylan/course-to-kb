# YouTube

```bash
bash SKILL/scripts/yt_playlist.sh list "<playlist URL>"
bash SKILL/scripts/yt_playlist.sh download "<playlist URL>" DIR
python3 SKILL/scripts/ingest_local.py DIR/videos --out KB/source/raw --course "<playlist name>"
```

- List first and agree what is in scope. The whole playlist is downloaded, at up to 720p, and numbered in the order YouTube lists it.
- **Look at that order.** A channel's videos come newest first: add `--reverse` so the oldest gets number 1.
- File names keep the video id, so `ingest_local.py` adds the link by itself. YouTube timestamps can be linked directly: `…&t=734s`.
- For videos that need a login, add `--profile "<Chrome profile>"`. This reads the cookies of that Chrome profile, so tell the user first; macOS may ask them to allow it.
- A single video URL works too.
- To add new videos later, run the same commands. Only new ones are fetched, and known lessons keep their numbers.
- To save disk space you can delete the videos once they are transcribed. Leave `videos/meta/` in place: it remembers what was fetched.
