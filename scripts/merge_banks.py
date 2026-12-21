#!/usr/bin/env python3
"""Merge extracted items into one de-duplicated bank per kind. No AI involved, so it is repeatable.

    python3 merge_banks.py WORK_DIR [--threshold 0.6]

Reads WORK_DIR/extract/<sourceId>/<kind>.json (written by templates/workflows/extract.js), each a JSON
list of items with an "id" and a "_src". Writes:
  banks/<kind>.json        merged items with new ids and times_seen
  banks/index/<kind>.txt   one line per item, so agents can scan the bank without loading the JSON
  banks/exclusions.jsonl   items marked "exclude": true, with the reason, so nothing vanishes silently

Two items merge when their main text is nearly the same. If the wording matches but the numbers differ,
or only one says "not" or "never", both are kept and marked "conflict": true. If merged items agree on
the main text but another field differs, the other version is kept in "_alternatives", and differing
numbers there mark a conflict too. Excluded items never merge with kept ones.
"""
import argparse
import glob
import json
import os
import re

# The field that says what an item is, per kind. Other kinds use the first text field.
KEY = {'questions': 'question', 'rules': 'rule', 'procedures': 'task', 'examples': 'title', 'pitfalls': 'mistake',
       'terms': 'term', 'tools': 'tool', 'claims': 'claim'}
EXACT = ('terms', 'tools')
STOP = set('the a an of to in on for and or is are be it this that you your with as at by from we i my if do does'.split())
META = ('id', '_src', 'times_seen', 'exclude', 'reason', 'conflict', 'topic', '_merged_from', '_conflicts_with')


def key_text(kind, it):
    k = KEY.get(kind)
    if k and it.get(k):
        return str(it[k])
    return next((v for f, v in it.items() if f not in META and isinstance(v, str) and v), '')


def tokens(text):
    return {w for w in re.findall(r"[^\W_]+(?:['.,][^\W_]+)*", text.lower()) if w not in STOP}


def similar(a, b, threshold):
    if not a or not b:
        return False
    both = len(a & b)
    return both / len(a | b) >= threshold or (min(len(a), len(b)) >= 4 and both / min(len(a), len(b)) >= 0.85)


NEGATION = re.compile(r"\b(not|no|never|avoid|without|cannot|don'?t|doesn'?t|can'?t|won'?t|shouldn'?t|mustn'?t|isn'?t|aren'?t)\b", re.I)


def negated(text):
    return bool(NEGATION.search(text.replace('\u2019', "'")))


def numbers(value):
    return set(re.findall(r'\d+(?:[.,:]\d+)*', json.dumps(value, ensure_ascii=False)))


def has_digit(t):
    return any(c.isdigit() for c in t)


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def merge_into(base, other):
    for k, v in other.items():
        if k in META:
            continue
        if base.get(k) in (None, '', [], {}):
            base[k] = v
        elif isinstance(base[k], list) and isinstance(v, list):
            base[k] += [x for x in v if x not in base[k]]
        elif base[k] != v and v not in (None, '', [], {}):
            alts = base.setdefault('_alternatives', {}).setdefault(k, [])
            if v not in alts:
                alts.append(v)
            n1, n2 = numbers(base[k]), numbers(v)
            if n1 and n2 and not (n1 <= n2 or n2 <= n1):
                base['conflict'] = True
    base['times_seen'] += other['times_seen']
    base['_src'] += [s for s in other['_src'] if s not in base['_src']]
    base.setdefault('_merged_from', []).append(other['id'])
    if other.get('conflict'):
        base['conflict'] = True


def dedupe(kind, items, threshold):
    out = []
    for it in items:
        text = key_text(kind, it)
        toks = tokens(text)
        words, nums = {t for t in toks if not has_digit(t) and t != 'always' and not NEGATION.fullmatch(t)}, {t for t in toks if has_digit(t)}
        clash = []
        for o, (otext, owords, onums) in out:
            if kind in EXACT:
                same = text.strip(' .').lower() == otext.strip(' .').lower()
            else:
                same = (words == owords if not words or not owords else similar(words, owords, threshold))
            if same and nums == onums and (kind in EXACT or negated(text) == negated(otext)):
                merge_into(o, it)
                break
            if same:
                clash.append(o)
        else:
            for o in clash:
                o['conflict'] = it['conflict'] = True
                o.setdefault('_conflicts_with', []).append(it['id'])
                it.setdefault('_conflicts_with', []).append(o['id'])
            out.append((it, (text, words, nums)))
    return [o for o, _ in out]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('work')
    ap.add_argument('--threshold', type=float, default=0.6, help='how alike two items must be to merge (default 0.6)')
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(glob.escape(a.work), 'extract', '*', '*.json')))
    if not files:
        raise SystemExit(f'nothing in {a.work}/extract/')
    banks = os.path.join(a.work, 'banks')
    os.makedirs(os.path.join(banks, 'index'), exist_ok=True)
    kinds = sorted({os.path.splitext(os.path.basename(f))[0] for f in files})
    with open(os.path.join(banks, 'exclusions.jsonl'), 'w', encoding='utf-8') as excl:
        for kind in kinds:
            items = []
            for f in files:
                if os.path.basename(f) != kind + '.json':
                    continue
                source = os.path.basename(os.path.dirname(f))
                for n, it in enumerate(json.load(open(f, encoding='utf-8')), 1):
                    it['id'] = f'{source}-{kind}-{n}'
                    it['times_seen'] = int(it.get('times_seen') or 1)
                    it['_src'] = as_list(it.get('_src')) or [source]
                    items.append(it)
            dropped = [i for i in items if i.get('exclude')]
            kept = dedupe(kind, [i for i in items if not i.get('exclude')], a.threshold)
            kept.sort(key=lambda i: (str(i.get('topic') or ''), -i['times_seen']))
            new_ids = {i['id']: f'{kind}-{n:03d}' for n, i in enumerate(kept, 1)}
            for i in kept:
                i['_old_id'], i['id'] = i['id'], new_ids[i['id']]
                if i.get('_conflicts_with'):
                    i['_conflicts_with'] = [new_ids.get(x, x) for x in i['_conflicts_with']]
            for i in dropped:
                excl.write(json.dumps({'kind': kind, 'id': i['id'], 'text': key_text(kind, i), 'reason': i.get('reason'), '_src': i['_src']}, ensure_ascii=False) + '\n')
            with open(os.path.join(banks, kind + '.json'), 'w', encoding='utf-8') as fh:
                json.dump(kept, fh, indent=1, ensure_ascii=False)
            with open(os.path.join(banks, 'index', kind + '.txt'), 'w', encoding='utf-8') as fh:
                fh.write('# id | topic | text | times seen | conflict\n')
                for i in kept:
                    line = key_text(kind, i)[:150].replace('\n', ' ')
                    fh.write(f"{i['id']} | {i.get('topic') or '-'} | {line} | {i['times_seen']} | {'conflict' if i.get('conflict') else ''}\n")
            print(f"{kind:12s} {len(items):5d} in, {len(kept):5d} kept, {len(dropped)} excluded, {sum(1 for i in kept if i.get('conflict'))} in conflict")


if __name__ == '__main__':
    main()
