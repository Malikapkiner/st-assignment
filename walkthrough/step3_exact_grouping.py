"""STEP 3 — Exact grouping: same compact key = same advertiser.

Question: How far do we get with just normalization + exact matching? Which name
          becomes the cluster's "canonical" name? What does this step MISS?
Run:  .venv/bin/python walkthrough/step3_exact_grouping.py
"""

import random
from collections import Counter

from _common import explain, load_names, pause, section, table, timer, title

from dedup.grouping import _canonical_rank, group_exact

title("STEP 3 — Exact grouping (dedup/grouping.py)")
names = load_names()

with timer("group_exact(132k names)"):
    clusters = group_exact(names)

dups = [c for c in clusters if len(c.names) > 1]
empty = [c for c in clusters if not c.key]

section("1) Result")
print(f"   {len(names):,} names → {len(clusters):,} groups (clusters)")
print(f"   groups with 2+ names (duplicates): {len(dups):,}")
print(f"   names in those groups            : {sum(len(c.names) for c in dups):,}")
print(f"   names with empty key (emoji etc.): {len(empty)}  → always stay alone")
sizes = Counter(min(len(c.names), 10) for c in dups)
print("\n   Group size distribution:")
for s in sorted(sizes):
    print(f"     {s if s < 10 else '10+':>4} names: {sizes[s]:>6,}")
pause()

section("2) The 8 largest groups")
for c in sorted(dups, key=lambda c: -len(c.names))[:8]:
    print(f"\n   key={c.key!r}  ({len(c.names)} names)  canonical → {c.canonical_name!r}")
    print(f"      {c.names[:8]}")
pause()

section("3) How is the canonical name chosen?")
explain("""
    For the group's 'display name', each name gets a ranking tuple; the SMALLEST wins:
      (is handle?, has ®/emoji?, letter+digit count, no spaces?,
       unnatural case?, -punctuation, alphabetical)
""")
mc = next(c for c in clusters if c.key == "mcdonalds")
rows = sorted(((n, *_canonical_rank(n)[:6]) for n in mc.names), key=lambda r: r[1:])
table(rows[:12], headers=("name", "handle", "symbol", "alnum", "no spaces", "case", "-punct"))
print(f"\n   ⇒ winner: {mc.canonical_name!r}")
pause()

section("4) 10 random groups — check them yourself (are they correct?)")
explain("""
    The '25/25 correct' claim in the README came from reading a sample by hand like this.
    The seed is fixed; change the seed in the code for a different sample.
""")
rng = random.Random(7)
for c in rng.sample(dups, 10):
    print(f"   {c.key!r:28} ← {c.names[:5]}")
pause()

section("5) What does this step MISS? → motivation for the next steps")
for prefix in ["benandjerrys", "lorealparis", "cineplex"]:
    related = [c for c in clusters if c.key.startswith(prefix)]
    print(f"\n   {len(related)} SEPARATE groups have a key starting with '{prefix}', e.g.:")
    for c in related[:8]:
        print(f"      {c.key!r:32} {c.names[:2]}")
explain("""

    Regional accounts like 'benandjerryscanada', 'lorealparisfrance' and typos
    like 'cineplexpctures' are still separate. Because the keys are not EXACTLY
    the same, exact grouping cannot merge them.

    Two separate solutions:
      * drop the region suffix and link if the remaining "base" matches  →  step4_regional.py
      * link if the keys are very similar (fuzzy)                         →  step5_fuzzy.py
""")
