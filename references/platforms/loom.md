# Loom

Put the share links in a text file, one per line. To replace a Loom title, add a tab and the title you want.

```bash
python3 SKILL/scripts/loom_pipeline.py --ids ids.txt --out KB/source/raw/recordings --manifest-only
python3 SKILL/scripts/loom_pipeline.py --ids ids.txt --out KB/source/raw/recordings --prompt "names, terms"
```

- The first command only lists titles, owners, dates and lengths, so the scope can be agreed. **If a title names a private person, put a neutral one in `ids.txt` now**, and run the first command again: the title becomes the file name. To leave one out, remove its line.
- Recordings are numbered `R01…` by upload date. To add more later, run it again with the new links: known ones keep their numbers and new ones go at the end.
- Not in English: add `--lang xx`.
- Only audio is downloaded, and it is deleted after transcription. Add `--video` to keep the video, also for one that is already transcribed; you need that to pull stills from a silent demo.
- The link must be one the user can open without signing in.
