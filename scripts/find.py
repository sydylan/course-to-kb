#!/usr/bin/env python3
"""Search a knowledge base's raw sources (transcripts, handouts, documents) for terms.

Prints the best-matching sources first, each with its notes file and the timestamped passages that
match, so the speaker's own words and examples can be read in place.

    python3 find.py "bulk fermentation" overnight
    python3 find.py "230 degrees" --max 8
    python3 find.py starter ratio --kb          # also search the kb/ notes
    python3 find.py --root ~/my-kb hydration

Terms are case-insensitive literals; a source matches if it contains any of them and ranks higher
the more different terms it contains. Needs source/raw/ (local only). Copied into each knowledge
base's tools/ folder; it finds the repo root from its own location, --root, or the current directory.
"""
import argparse
import glob
import os
import re

STAMP = re.compile(r"^\**\[(\d+:\d{2}(?::\d{2})?)\]\**\s*")


def find_root(explicit):
    if explicit:
        return os.path.abspath(explicit)
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.dirname(here), here, os.getcwd()):
        if os.path.isdir(os.path.join(cand, 'source', 'raw')):
            return cand
    return os.getcwd()


def sources(root, raw, include_kb):
    raw, root = glob.escape(raw), glob.escape(root)
    pats = [
        ("lesson", os.path.join(raw, "lessons", "*", "transcript.md")),
        ("recording", os.path.join(raw, "recordings", "*", "transcript.md")),
        ("transcript", os.path.join(raw, "**", "*.transcript.md")),
        ("transcript", os.path.join(raw, "**", "transcripts", "*.txt")),
        ("lesson text", os.path.join(raw, "lessons", "*", "lesson-text.md")),
        ("handout", os.path.join(raw, "lessons", "*", "attachments", "*.extracted.txt")),
        ("document", os.path.join(raw, "documents", "*", "*.extracted.txt")),
        ("compiled", os.path.join(raw, "**", "*-Transcripts.md")),
    ]
    seen = set()
    for kind, pat in pats:
        for path in sorted(glob.glob(pat, recursive=True)):
            if path not in seen:
                seen.add(path)
                yield kind, path
    if include_kb:
        for path in sorted(glob.glob(os.path.join(root, "kb", "**", "*.md"), recursive=True)):
            if "/_reports/" not in path:
                yield "notes", path


def notes_for(root, raw, path):
    """The kb notes file for a raw lesson or recording folder, if there is one."""
    rel = os.path.relpath(path, raw).split(os.sep)
    if len(rel) >= 3 and rel[0] in ("lessons", "recordings"):
        notes = os.path.join(root, "kb", rel[0], rel[1] + ".md")
        if os.path.exists(notes):
            return os.path.relpath(notes, root)
    return None


def title_of(lines, path):
    for line in lines[:5]:
        if line.startswith("# "):
            return line[2:].replace("Transcript: ", "").strip()
    return os.path.basename(os.path.dirname(path)) if os.path.basename(path).startswith('transcript') else os.path.basename(path)


def passages(lines):
    """(timestamp or line number, text) units: transcript paragraphs, else lines."""
    for i, line in enumerate(lines, 1):
        text = line.strip()
        if not text:
            continue
        m = STAMP.match(text)
        yield (f"[{m.group(1)}]" if m else f"l.{i}"), STAMP.sub("", text)


def snippet(text, term, width):
    i = text.lower().find(term)
    start, end = max(0, i - width), min(len(text), i + len(term) + width)
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("terms", nargs="+")
    ap.add_argument("--root", help="KB repo root (default: detected)")
    ap.add_argument("--max", type=int, default=4, help="passages shown per source (default 4)")
    ap.add_argument("--top", type=int, default=12, help="sources shown (default 12)")
    ap.add_argument("--width", type=int, default=160, help="characters of context each side")
    ap.add_argument("--kb", action="store_true", help="also search the kb/ notes")
    args = ap.parse_args()
    root = find_root(args.root)
    raw = os.path.join(root, "source", "raw")
    terms = [t.lower() for t in args.terms]

    results = []
    for kind, path in sources(root, raw, args.kb):
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        hits, found = [], set()
        for stamp, text in passages(lines):
            low = text.lower()
            matched = [t for t in terms if t in low]
            if matched:
                found.update(matched)
                hits.append((stamp, snippet(text, matched[0], args.width)))
        if hits:
            results.append((len(found), len(hits), kind, path, title_of(lines, path), hits))

    if not results:
        print("No matches.")
        return
    results.sort(key=lambda r: (-r[0], -r[1]))
    for n_terms, n_hits, kind, path, title, hits in results[: args.top]:
        print(f"\n## {title}  ({kind}; {n_terms}/{len(terms)} terms, {n_hits} passages)")
        print(f"   {os.path.relpath(path, root)}")
        notes = notes_for(root, raw, path)
        if notes:
            print(f"   notes: {notes}")
        for stamp, text in hits[: args.max]:
            print(f"   {stamp} {text}")
    if len(results) > args.top:
        print(f"\n({len(results) - args.top} more sources; raise --top to see them)")


if __name__ == "__main__":
    main()
