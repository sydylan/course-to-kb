# Notes mode

Three layers, each made only from the one below it:

1. **Source**: the original, and local copies in `source/raw/`. When a note and the source disagree, the source wins.
2. **Notes**: one file per lesson or recording, paraphrased by theme, with timestamps and a line saying how it was checked.
3. **Pages that cut across**: topics, overview, glossary, gaps. Every claim cites the notes.

## Order of work

1. **Raw is complete.** Everything with sound has a `transcript.md`, every PDF has `.extracted.txt` and `.pages/`, and `transcript_check.py` has been read.
2. **Set up `tools/`** (see SKILL.md step 4) **and fill in the briefs**, saved in `KB/work/briefs/`. `{{PURPOSE}}` is what the user said they want to do. `{{NAMES_OK}}` lists the teachers, guests and public figures who may be named. `{{MISHEARINGS}}` starts small and grows.
3. **One lesson first.** Write it, check it, show the user. Changing the format now is cheap.
4. **Write wave.** Two to four short lessons per agent, about an hour of video in total; anything over 40 minutes gets its own agent. Agents read the brief first and the source in full.
5. **Check wave.** A different agent, one or two files each, starting as soon as a writer is done. Checkers read the source *before* the notes. Append each count to `kb/_reports/verify-counts.txt` as `NN count`.
6. **Recordings**, the same two waves with `recordings-brief.md` added.
7. **Topic pages.** Choose them from what the user wants to do, not from the table of contents. Five to fifteen is usual. Write a paragraph for each naming everything it must cover: that is the writer's spec and the checker's yardstick. Check them in pairs.
8. **Overview, glossary, gaps.** The agents' reports in `kb/_reports/` are the raw material for the last two. Check them too.
9. **Repo files, then the index, then the link check**, in that order: the README links to the index.

If the first hand-back shows a problem with a path or the brief, fix the brief before launching the rest.

## Why every file gets checked

Notes written from machine transcripts need it. Expect several corrections in a typical file and dozens in a long one. The usual errors:

- timestamps a paragraph off
- advice credited to the wrong person
- garbled names stated as fact
- "probably" turned into "is"
- two positions blended into one
- content left out

So the generated README has a trust table. Fill it with the run's real numbers.
