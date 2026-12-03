"""STEP 1 — Naive baseline: grouping with simple keys.

Question: How many duplicates do the simplest methods find, and where do they fall short?
Run:  .venv/bin/python walkthrough/step1_naive_baseline.py
"""

import re
from collections import defaultdict

from _common import explain, load_names, pause, section, table, title

from dedup.normalize import compact_key

title("STEP 1 — Naive baseline")
explain("""
    Idea: derive a "key" from every name; names with the same key belong to the
    same advertiser. We will make the key progressively smarter and measure how
    many duplicates we find at each level.
""")

names = load_names()
NON_ALNUM = re.compile(r"[\W_]+")

LEVELS = [
    ("A) raw string", lambda n: n),
    ("B) lowercase", lambda n: n.casefold()),
    ("C) lowercase + drop non-alphanumerics", lambda n: NON_ALNUM.sub("", n.casefold())),
    ("D) dedup.normalize.compact_key", compact_key),
]


def group(key_fn):
    groups = defaultdict(list)
    for n in names:
        k = key_fn(n)
        if k:
            groups[k].append(n)
    dups = [g for g in groups.values() if len(g) > 1]
    return dups


section("1) How many duplicate groups at each level?")
rows = []
for label, fn in LEVELS:
    dups = group(fn)
    rows.append((label, f"{len(dups):,}", f"{sum(map(len, dups)):,}"))
table(rows, headers=("key", "duplicate groups", "names in groups"))
explain("""

    → A: zero (the data is already distinct). B: case differences alone find ~6k groups.
    → C: dropping punctuation is a BIG jump. '@benandjerrys' and 'Ben & Jerry's'
      are still separate, but '@McDonalds' and 'McDonald's' are now the same.
    → D: the project's real normalization. It catches what C misses (next step).
""")
pause()

section("2) Which key does the same name get at each level?")
examples = ["@McDonalds", "McDonald's", "McDonald’s", "McDonald's®",
            "McDonald's Corporation", "@benandjerrys", "Ben & Jerry's",
            "Penske System, Inc.", "L'Oréal Paris", "@lorealparis", "FUEL™"]
for ex in examples:
    print(f"\n   {ex!r}")
    for label, fn in LEVELS[1:]:
        print(f"      {label[:2]} → {fn(ex)!r}")
pause()

section("3) Examples that level C misses and D catches")
c_fn, d_fn = LEVELS[2][1], LEVELS[3][1]
by_d = defaultdict(list)
for n in names:
    k = d_fn(n)
    if k:
        by_d[k].append(n)
shown = 0
for k, group_names in by_d.items():
    if len({c_fn(n) for n in group_names}) > 1 and len(group_names) <= 5:
        print(f"   D key={k!r:30}  ← {group_names}")
        shown += 1
        if shown == 15:
            break

explain("""

    Why the difference? '&' → 'and', '™' (NFKC turns it into the letters 'TM'!),
    suffixes like 'Inc'/'LLC', a leading 'The', accents ('é' → 'e')...
    Each of these is unpacked one by one in the next step →  step2_normalize.py
""")
