"""STEP 5 — Fuzzy matching and parameter decisions.

Question: How do we catch typos without merging different brands?
          WHY threshold=92, min length=9, 3-letter blocking and the digit guard?
Run:  .venv/bin/python walkthrough/step5_fuzzy.py
"""

import random
import re
import sys
import time
from collections import defaultdict

from rapidfuzz import fuzz, process

from _common import explain, load_names, pause, section, table, timer, title

from dedup import matching
from dedup.grouping import group_exact

title("STEP 5 — Fuzzy matching (dedup/matching.py: fuzzy_edges)")
DIGITS = re.compile(r"\d+")
rng = random.Random(42)

section("1) Similarity score: fuzz.ratio")
explain("""
    fuzz.ratio = 100 × (1 − edits / (len(a) + len(b)))   (only insertions/deletions count)
    The same single-letter error lowers the score much more on a short key:
""")
pairs = [("cineplexpictures", "cineplexpctures"), ("redbaronpizza", "redbaronpizzas"),
         ("citibank", "citbank"), ("paypalde", "paypaldev"),
         ("newyorkmetsonfanatics", "newyorkjetsonfanatics"),
         ("startcreating", "startscreaming"), ("gerber", "gerbercanada")]
table([(a, b, f"{fuzz.ratio(a, b):.1f}") for a, b in pairs], headers=("key A", "key B", "ratio"))
pause()

names = load_names()
clusters = group_exact(names)
keys = [c.key for c in clusters if c.key]
print(f"\n   Number of keys to compare: {len(keys):,}")


def candidates(key_list, threshold, min_len=0, prefix=3):
    """A copy of matching.fuzzy_edges, but WITHOUT applying the digit guard.

    Returns (a, b, score, digit_ok), so the effect of each guard can be seen separately.
    prefix=0 → no blocking (all pairs).
    """
    blocks = defaultdict(list)
    for k in key_list:
        if len(k) >= min_len:
            blocks[k[:prefix]].append(k)
    out = []
    for members in blocks.values():
        for pos, k in enumerate(members):
            for other, score, _ in process.extract(k, members[pos + 1:], scorer=fuzz.ratio,
                                                   score_cutoff=threshold, limit=None):
                out.append((k, other, score, DIGITS.findall(k) == DIGITS.findall(other)))
    return out


section("2) Blocking: why do we only compare keys that share the first 3 letters?")
explain("""
    All pairs of 107k keys ≈ 5.7 billion comparisons. Here we compare both approaches
    on a random sample of 8,000 keys (all-pairs on the full data takes a few minutes).
""")
sample = rng.sample([k for k in keys if len(k) >= 9], 8000)
t0 = time.perf_counter()
allpairs = candidates(sample, 92, prefix=0)
t_all = time.perf_counter() - t0
t0 = time.perf_counter()
blocked = candidates(sample, 92, prefix=3)
t_blk = time.perf_counter() - t0
print(f"   NO blocking  : {len(allpairs):4} pairs, {t_all:.2f} s")
print(f"   WITH blocking: {len(blocked):4} pairs, {t_blk:.2f} s")
lost = {(a, b) for a, b, *_ in allpairs} - {(a, b) for a, b, *_ in blocked}
print(f"\n   Pairs lost by blocking ({len(lost)}):")
for a, b in list(lost)[:10]:
    print(f"      {a!r:34} ~ {b!r}")
explain("""
    → Blocking has two effects:
      (+) speed: the number of comparisons drops ~100x.
      (+) precision: different brands that only share a generic ENDING are filtered out
          (README: 'pwcdeutschland' ~ 'wowdeutschland').
      (−) recall: REAL matches with a typo in the first 3 letters are missed too
          (like 'worldsoccershop' ~ 'wrldsoccershop' above).
    To see which pairs are lost on the full data (~3 min):
        .venv/bin/python walkthrough/step5_fuzzy.py --allpairs
""")
if "--allpairs" in sys.argv:
    full_keys = [k for k in keys if len(k) >= 9]
    with timer("all-pairs on the full data"):
        full_all = {(a, b) for a, b, _, ok in candidates(full_keys, 92, prefix=0) if ok}
    full_blk = {(a, b) for a, b, _, ok in candidates(full_keys, 92, prefix=3) if ok}
    lost_full = sorted(full_all - full_blk)
    print(f"   all-pairs: {len(full_all):,} pairs, blocking: {len(full_blk):,} pairs, "
          f"lost: {len(lost_full):,}. 25 random ones:")
    for a, b in rng.sample(lost_full, min(25, len(lost_full))):
        print(f"      {fuzz.ratio(a, b):5.1f}  {a!r:34} ~ {b!r}")
    explain("""
    → Mixed: some are missed real matches ('coffeeclubaustralia' ~
      'thecoffeeclubaustralia'), some are errors that blocking luckily filtered out
      ('menshealth...' ~ 'womenshealth...', 'cuny...' ~ 'nyu...').
""")
pause()

section("3) Threshold: read samples from score bands (min_len=9, digit guard on)")
with timer("threshold=85 candidates on the full data"):
    cands = [c for c in candidates(keys, 85, min_len=9) if c[3]]
bands = [(85, 88), (88, 92), (92, 95), (95, 101)]
for lo, hi in bands:
    band = [c for c in cands if lo <= c[2] < hi]
    print(f"\n   [{lo}–{min(hi, 100)}) band: {len(band):,} pairs. 8 random ones:")
    for a, b, s, _ in rng.sample(band, min(8, len(band))):
        print(f"      {s:5.1f}  {a!r:34} ~ {b!r}")
explain("""

    Decide for yourself: in which band do wrong matches (different brands) become common?
    Note: most pairs in the lower bands are different country accounts of the same brand
    ('mercedesbenzde' ~ 'mercedesbenzkr'). These are already linked in step4.
    The dangerous ones are different brands like 'coffeepack' ~ 'coffeestack'.
    The choice in the README: below 92, errors like 'startcreating ~ startscreaming' (88.9)
    become frequent → DEFAULT_FUZZY_THRESHOLD = 92.
""")
pause()

section("4) Minimum key length: why 9?")
short = [c for c in candidates(keys, 92, min_len=5) if c[3] and min(len(c[0]), len(c[1])) < 9]
print(f"   With min_len 5 instead of 9, {len(short):,} extra pairs would appear. Examples:")
for a, b, s, _ in rng.sample(short, min(15, len(short))):
    print(f"      {s:5.1f}  {a!r:20} ~ {b!r}")
explain("""
    → On short keys a single letter is likely to mean a different company
      ('citbank'~'citibank', 'paypalde'~'paypaldev'). The cost: missing short typos
      like 'epicgame'. We chose precision.
""")
pause()

section("5) Digit guard: keys with different numbers do not match")
rejected = [c for c in candidates(keys, 92, min_len=9) if not c[3]]
print(f"   Pairs rejected by the guard: {len(rejected):,}. Examples:")
for a, b, s, _ in rng.sample(rejected, min(10, len(rejected))):
    print(f"      {s:5.1f}  {a!r:34} ~ {b!r}")
explain("""
    → 'Galaxy S24' vs 'S25', 'store 59' vs 'store 90': different product/branch/account.
""")
pause()

section("6) Verification with the real function")
with timer("matching.fuzzy_edges"):
    edges = matching.fuzzy_edges(clusters)
mine = [c for c in candidates(keys, 92, min_len=9) if c[3]]
print(f"   matching.fuzzy_edges: {len(edges):,} links   |   the copy in this script: {len(mine):,}")
explain("""

    We now have three kinds of links: exact groups + regional links + fuzzy links.
    To turn the links into clusters →  step6_union_find.py
""")
