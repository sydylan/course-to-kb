# Bank mode: structured items instead of prose

For knowledge that will feed something else: a bot, flashcards, a handbook, a search index. The result is JSON lists of small items (questions, rules, procedures, examples…), each with its source.

1. **Decide the kinds.** Start from `DEFAULT_KINDS` in `templates/workflows/extract.js` and cut or add to suit the material. Recipes might want `ingredients`; a language course might want `phrases`. A new kind's first field should be the text that identifies the item; add it to `KEY` in `merge_banks.py` if it isn't.
2. **Write the rules.** Fill in `templates/RULES.md.tmpl` and save it as `KB/work/RULES.md`.
3. **Try one source** and look at the items with the user. If they are vague, sharpen the rules.
4. **Extract**, one agent per source, each writing `work/extract/<sourceId>/<kind>.json`. The workflow does this; so does the Agent tool with the same prompt. Split very long sources and group very short ones.
5. **Merge**: `python3 SKILL/scripts/merge_banks.py KB/work`. No AI, so it is repeatable. It joins near-duplicates and counts how often each came up. It marks a conflict when two sources give different numbers, or one says "do" and the other "don't". When merged items differ in another field, such as the answer, the other version is kept in `_alternatives`.
6. **Review** the conflicts (look in `_alternatives` too), `banks/exclusions.jsonl`, and a sample of items against their sources. Agents checking a sample should read the source passage, not trust the item.
7. **Use it.** Agents should read `banks/index/<kind>.txt` (one line per item) and look up only the items they need.

`times_seen` is useful on its own: the questions that come up most are the ones to answer first.

`_src` records where each item came from. Keep it. It lets anyone trace an item back.
