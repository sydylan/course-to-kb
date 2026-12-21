# Brief: the pages that sit across everything

<!-- Template. Write these after the topic pages, then check each with topic-verify-brief.md. -->

You are writing one of the cross-cutting pages for {{NAME}}. Work only from files under `{{KB_ROOT}}/kb/`: topics, lessons, recordings and `_reports/`. Follow the standards in `{{TOPIC_BRIEF}}`: cite everything, keep hedges, name no private people.

- **`kb/00-overview.md`**: the one page to read first. What the material is for, the whole method in working order, a map of the lessons, and reading paths ("if you want to X, read…"). No facts that are not in a cited file.
- **`kb/glossary.md`**: one entry per term, with a one-sentence plain definition and a citation. Sections: the source's own names, general vocabulary, tools (dated), and **common mis-hearings**, so someone reading a raw transcript can decode it. If the source uses a term without defining it, give a short general definition and mark it *(general definition, not from the source)*.
- **`kb/gaps.md`**: everything that could not be read or verified, item by item: material not covered, damaged recordings, things only shown on screen, names and numbers that stayed unclear. Each item says where it is and what the reader can do about it.
- **`kb/topics/contradictions.md`**, only if there are enough to need it: each disagreement, the two positions, who and when. No winners.

Run `python3 tools/check_links.py` from the KB root and fix what it reports. Return the file, what you drew on, and anything you could not place.
