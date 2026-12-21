# Brief: writing a topic page for the {{NAME}} knowledge base

<!-- Template. Start only when the notes have been written AND checked. -->

Notes on each lesson exist and have been checked against the source. You are writing the next layer: a **page that cuts across them**, where every claim links to the notes it came from. The reader wants to {{PURPOSE}}.

- Notes: `{{KB_ROOT}}/kb/lessons/` and, if present, `{{KB_ROOT}}/kb/recordings/`
- Agents' reports, useful for finding disagreements: `{{KB_ROOT}}/kb/_reports/`
- You write to `{{KB_ROOT}}/kb/topics/<file>.md`; the file name is in your task
- House style: `{{TOPIC_STYLE_EXAMPLE}}`

## How to work

1. Read every notes file named in your task in full, then search the rest for your topic's key terms.
2. Build the page around **what to do, in the order you would do it**, not lesson by lesson. Merge what several lessons say about one step and cite them all.
3. **Every claim carries a citation**: `([18](../lessons/18-slug.md))` or `([R04](../recordings/R04-slug.md))`. Use real file names.
4. State only what the notes state. Keep their hedges. Label any inference of your own.
5. **Where sources disagree, record both**, with who and when. Pick a winner only if a source says it replaces the other.
6. Date anything that goes stale. Do not name private people.

## Page structure

```markdown
# <Topic>

<2 or 3 sentences: what this page lets you do.>

**Built from:** [NN](../lessons/…) · [NN](../lessons/…)

## The short version
## <Sections in working order, with tables and checklists where they help>
## Where the sources disagree
## What is not covered
## Related
```

Plain, direct and dense. Usually 10–30 KB. Return: the file, the notes you read in full, the disagreements recorded, and what you could not find support for. If the notes say nothing about something you were asked to cover, say so; do not fill the gap from general knowledge.
