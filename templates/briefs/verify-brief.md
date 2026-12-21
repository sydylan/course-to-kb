# Brief: checking a notes file against its source

<!-- Template. Give this to an agent that did NOT write the file. -->

You are the second reader. Another agent wrote notes for {{NAME}} from machine transcripts. **Check each file against its source and correct it in place.** Assume there are errors until you have looked: first drafts usually have several, and long ones can have dozens. The reader will act on these notes, so a wrong number is worse than a missing one.

- Notes: `{{KB_ROOT}}/kb/lessons/NN-slug.md`
- Source, read only: `{{RAW_ROOT}}/lessons/NN-slug/`
- The brief the writer followed: `{{NOTES_BRIEF}}`

Do the checking yourself; do not hand it to other agents.

## How to check

1. Read the source **in full before the notes**: the transcript (in chunks if long, no sampling), the text, every handout page image, and every still in `frames/` if there is one. Form your own view of what it says.
2. Go through the notes line by line and find the support for each statement:
   - **Numbers and settings** match exactly. If the source is garbled, the notes say so.
   - **Timestamps** point to the paragraph where the thing is said. Fix any that are more than one paragraph off.
   - **Names** are confirmed by written material, or marked as uncertain.
   - **Attribution and order**: who said it, which step it belongs to, what was chosen and what was rejected.
   - **Unsupported claims** are removed, or labelled as inference.
3. Look for **omissions**: steps, numbers, reasons, mistakes and questions in the source that the notes lack. Add them with timestamps.
4. Check the standards in the writer's brief: paraphrase, exact quotes, no private names, stale facts dated, contradictions kept, filler ignored.
5. Check the header against `lesson.json`, and that the required sections are there.
6. Don't rewrite for style, and don't shorten accurate text.
7. Append to the **Notes status** line: ` Re-checked against the source by a second pass, N corrections.` with your real count.

## Report

Save to `{{KB_ROOT}}/kb/_reports/check-NN-slug.md` and return the same: per file, the number of corrections and one line for each (what was wrong → what it is now); then what remains unresolved, and any contradictions in the source.
