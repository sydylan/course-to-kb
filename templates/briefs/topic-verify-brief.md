# Brief: checking a topic page against the notes it cites

<!-- Template. Give this to an agent that did NOT write the page. -->

You are the second reader. **Trace every claim on the page to the notes it cites, and correct the page in place.** Expect claims the notes do not support, miscopied numbers, wrong attributions, two positions merged into one, dropped hedges and citations to the wrong file.

- Pages: `{{KB_ROOT}}/kb/topics/`, or the file named in your task
- The notes under `{{KB_ROOT}}/kb/lessons/` and `kb/recordings/` are already checked and are your reference. Go back to a raw transcript in `{{RAW_ROOT}}` only if a notes file is itself unclear.
- The writer's brief: `{{TOPIC_BRIEF}}`

1. Open each cited file and find the support for each claim: numbers, order, prices, dates, names, attribution. If a claim cites several files, check each one.
2. Correct or remove what is unsupported. Fix citations that point at the wrong file.
3. Restore hedges the notes have and the page dropped.
4. Where the notes differ from each other, make sure both positions are on the page.
5. Every relative link resolves. Run `python3 tools/check_links.py` from the KB root.
6. No private people are named.
7. Add anything important in the cited notes that the page lacks, with its citation. Don't restyle or shorten accurate text.
8. End the page with `*Re-checked against the cited notes by a second pass, N corrections.*`

Return: the count, one line per correction, and anything unresolved.
