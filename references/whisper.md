# Local transcription

Uses [whisper.cpp](https://github.com/ggml-org/whisper.cpp) with the `large-v3-turbo` model. Nothing is uploaded. On an Apple Silicon Mac it takes roughly 10 seconds per 6 minutes of audio; an older or CPU-only machine can be many times slower, so time one file first. Smaller models are faster and much worse at names. `check_tools.sh` prints the install commands.

## Getting good results

- **Always pass `--prompt`** with the people, products and jargon to expect, comma-separated.
- If the source came with captions, use them: they line up with the player. Transcribe locally where there are none, or where the captions are poor.
- `--lang` takes a language code, or `auto`.
- Two jobs at once is right for a laptop (`--jobs 2`).

## What the writing agents need to know

- There are no speaker labels. `--speaker-breaks` starts a new paragraph where whisper hears a change, which helps on calls.
- Over silence it invents filler: "Thank you.", "Bye.", a sentence repeated for a minute. A long run of it means nobody was talking.
- It mis-hears the same name the same way each time. Once known, put it in the briefs and the glossary.

## Rescuing a bad transcript

| Symptom | Fix |
|---|---|
| Every line starts with the same name | `python3 SKILL/scripts/transcribe_missing.py KB/source/raw --only NN-slug --mc0 --prompt "…"` |
| A few minutes are garbage | Cut them out (`ffmpeg -ss 16:30 -to 19:00 -i in.mp4 -vn part.wav`), transcribe that alone, add the start time to its timestamps and patch it in |
| No speech at all | Check that the file has audio (`ffprobe`). If it is a silent screen recording, sample frames and write from those (SKILL.md step 2) |
| Names are wrong everywhere, or the captions that came with it are poor | Improve `--prompt` and redo with `--only NN-slug [NN-slug …]`; it replaces `transcript.md` |

`--only` is for lessons. To redo a Loom recording, delete its `transcript.md` and run `loom_pipeline.py` again. For loose files use `transcribe.py FILE --force`, which takes `--mc0` and `--speaker-breaks` too.

## The transcript.md format

A header (title, source, how it was made), then paragraphs of about 30 seconds, each led by `[m:ss]`, or `[h:mm:ss]` past an hour. The briefs, `find.py` and every citation depend on this shape.
