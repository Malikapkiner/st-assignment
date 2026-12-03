"""STEP 4 — Regional variants: "Ben & Jerry's Canada" ~ "Ben & Jerry's".

Question: Which groups merge once the country/region suffix is dropped? Where does the rule go wrong?
Run:  .venv/bin/python walkthrough/step4_regional.py
"""

from collections import defaultdict

from _common import explain, load_names, pause, section, timer, title

from dedup.grouping import group_exact
from dedup.normalize import regional_base, tokenize

title("STEP 4 — Regional variants (normalize.regional_base + matching.regional_edges)")

section("1) regional_base: drop the trailing region marker")
examples = [
    "Ben & Jerry's Canada", "@lorealcanada", "@20thCenturyStudiosBrasil",
    "Tempur-Pedic CDN", "Disney Store UK", "Disney Store FR",
    "campus", "Bonus", "Canada", "AU Japan", "Ben & Jerry's",
]
for n in examples:
    print(f"   {n!r:32} tokens={tokenize(n)!s:38} base={regional_base(n)!r}")
explain("""

    Rules:
      * If the trailing SEPARATE token is a region code/name, it is dropped ('cdn', 'uk', 'canada').
      * Long region names (≥5 letters) are dropped even when glued on ('lorealcanada').
      * 2-letter codes are NOT dropped when glued on: 'campus' ends in 'us' but is not a region.
      * If the remaining base is shorter than 4 characters → None ('Canada' alone, 'AU Japan').
      * No region marker → None (no link is produced).
""")
pause()

names = load_names()
clusters = group_exact(names)

section("2) Trace regional_edges step by step on a small example")
explain("""
    First, recall the problem. After step 3 we have EXACT GROUPS.
    Each group has a key and a list of names. What we want to merge are groups
    that have different keys but belong to the same brand.

    To see how, we take 7 names from the real data and do the same thing at a small scale.
""")
from dedup.matching import regional_edges  # noqa: E402

mini_names = [
    "Ben & Jerry's", "@benandjerrys",   # same key → already one group in step3
    "Ben & Jerry's Canada",
    "Ben & Jerry's France",
    "Disney Store UK",
    "Disney Store FR",                  # Disney's 'main' account is NOT in this list
    "Nike",                             # no region suffix, should not link to anything
]
mini = group_exact(mini_names)

print("\n   STEP A — step3's output: 6 exact groups (numbered)")
for i, c in enumerate(mini):
    print(f"      group #{i}: key={c.key!r:22} names={c.names}")
pause()

explain("""

    STEP B — For every group we ask two questions:
      1) What is the group's own key?
      2) What remains if we drop the region suffix from the group's names (regional_base)?
    Think of every resulting string as a LABEL. We write the group under that label.
    (A "bucket" is exactly this: a label and the group numbers written under it.
     In the code it is a dictionary called by_base: {label: {group numbers}}.)
""")
mini_by_base: dict[str, set[int]] = defaultdict(set)
for i, c in enumerate(mini):
    print(f"\n      group #{i} ({c.names[0]!r}):")
    mini_by_base[c.key].add(i)
    print(f"         its own key      → write under label '{c.key}'")
    for n in c.names:
        b = regional_base(n)
        if b:
            mini_by_base[b].add(i)
            print(f"         base({n!r}) = {b!r} → also write under label '{b}'")
        else:
            print(f"         base({n!r}) = None  (no region suffix, no extra label)")
pause()

print("\n   STEP C — final state of the dictionary (label → groups written under it):")
for label, members in mini_by_base.items():
    who = ", ".join(f"#{i} {mini[i].names[0]!r}" for i in sorted(members))
    mark = "  ← 2+ groups: LINK" if len(members) > 1 else ""
    print(f"      {label!r:24} {{{who}}}{mark}")
explain("""

    How to read it:
      * The 'benandjerrys' label has 3 groups. #0 is there because it is its OWN KEY;
        Canada and France are there because the same string REMAINS AFTER DROPPING
        THE REGION SUFFIX.
        → all three are the same family.
      * The 'disneystore' label has UK and FR. There is no group called 'Disney Store',
        but both have the same base → they still get linked to each other.
      * Labels with a single group ('nike', 'benandjerryscanada'...) produce nothing.

    Why do we also register the group under its own key? Because the name
    'Ben & Jerry's' has no region suffix, so its base is None. Without registering
    its own key, the main account would never enter the 'benandjerrys' label and
    could not be linked to Canada/France.
""")
pause()

explain("""

    STEP D — Produce links (edges) for every label with 2+ groups.
    Linking all pairs means 3 links for 3 groups, but 780 links for 40 groups.
    For union-find, "can everyone reach everyone through some path" is enough.
    So an ANCHOR is chosen and the others link only to it (a star):
    39 links for 40 groups. The preferred anchor is the group whose key equals
    the label itself (i.e. the main account #0 for 'benandjerrys').
""")
for e in regional_edges(mini):
    print(f"      group #{e.a} {mini[e.a].names[0]!r:22} ── group #{e.b} {mini[e.b].names[0]!r:24}"
          f"  (match_type={e.match_type}, score={e.score:.1f})")
explain("""

    Result: 2 links for the Ben&Jerry's family (#0–Canada, #0–France), 1 link for Disney.
    Nike has no link. There is no direct link between Canada and France; the
    union-find in step6 will put both in the same cluster through #0.

    score is for information only (fuzz.ratio). The linking decision ignores the score
    and only looks at sharing a label. That is why low-scoring regional links
    are still considered reliable.
""")
pause()

section("2b) The same thing on the full data")
with timer("regional_edges"):
    edges = regional_edges(clusters)
touched = {i for e in edges for i in (e.a, e.b)}
print(f"   {len(edges):,} links produced, affecting {len(touched):,} exact groups")
pause()

section("3) Example families")
by_base = defaultdict(set)
for idx, c in enumerate(clusters):
    if c.key:
        by_base[c.key].add(idx)
        for n in c.names:
            b = regional_base(n)
            if b:
                by_base[b].add(idx)
for base in ["benandjerrys", "lorealparis", "disneystore", "samsung"]:
    members = by_base.get(base, set())
    print(f"\n   base={base!r}: {len(members)} exact groups merge, examples:")
    for i in sorted(members, key=lambda i: clusters[i].key)[:10]:
        print(f"      {clusters[i].key!r:30} {clusters[i].names[:2]}")
pause()

section("4) Where the rule goes wrong: generic base")
members = by_base.get("visit", set())
print(f"   base='visit' → {len(members)} groups fall into one family:")
for i in sorted(members)[:12]:
    print(f"      {clusters[i].names[:2]}")
explain("""

    'Visit Thailand' and 'Visit Turkey' are two DIFFERENT tourism bodies, but both
    reduce to the base 'visit'. The README lists this as a "false positive"; the
    suggested fix: a stop-list of generic bases or TF-IDF weighting.
""")
pause()

section("5) Alternative design: what if we dropped the region suffix from the key up front?")
explain("""
    Question: Without the label/anchor machinery, if we computed the key up front as
        key = regional_base(name) if it exists, otherwise compact_key(name)
    then 'Ben & Jerry's Canada' would directly get the key 'benandjerrys'
    and fall into the same group already in step3. Wouldn't that be simpler?

    Let's try: we run both pipelines all the way (including fuzzy + union-find)
    and compare.
      CURRENT     : exact groups by compact_key → regional links → fuzzy links
      ALTERNATIVE : exact groups by region-free key → fuzzy links (no regional step)
""")
import random  # noqa: E402

from dedup.clustering import merge_clusters  # noqa: E402
from dedup.grouping import Cluster  # noqa: E402
from dedup.matching import fuzzy_edges  # noqa: E402
from dedup.normalize import compact_key  # noqa: E402


def alt_key(name: str) -> str:
    return regional_base(name) or compact_key(name)


# ALTERNATIVE exact groups (same logic as group_exact, only the key differs)
alt_by_key: dict[str, list[str]] = defaultdict(list)
alt_exact: list[Cluster] = []
for n in dict.fromkeys(names):
    k = alt_key(n)
    if k:
        alt_by_key[k].append(n)
    else:
        alt_exact.append(Cluster(key="", names=[n]))
alt_exact.extend(Cluster(key=k, names=v) for k, v in alt_by_key.items())

with timer("run both pipelines"):
    cur_final = merge_clusters(clusters, edges + fuzzy_edges(clusters))
    alt_final = merge_clusters(alt_exact, fuzzy_edges(alt_exact))


def dup_members(final):
    return {m.name: m.match_type for c in final if len(c.members) > 1 for m in c.members}


def dup_sets(final):
    return {frozenset(m.name for m in c.members) for c in final if len(c.members) > 1}


cur_t, alt_t = dup_members(cur_final), dup_members(alt_final)
cur_s, alt_s = dup_sets(cur_final), dup_sets(alt_final)
pause()

section("5a) How different are the clusters?")
print(f"   {'':34}{'CURRENT':>10}{'ALTERNATIVE':>13}")
print(f"   {'duplicate clusters':34}{len(cur_s):>10,}{len(alt_s):>13,}")
print(f"   {'names in clusters':34}{len(cur_t):>10,}{len(alt_t):>13,}")
print(f"   {'identical clusters':34}{len(cur_s & alt_s):>10,}"
      f"   ({100 * len(cur_s & alt_s) / len(cur_s):.0f}% of the current clusters)")
explain("""

    → The vast majority of clusters are the SAME in both designs.
      The remaining difference comes mainly from fuzzy now running on shortened keys.
      So the answer to "who is the same as whom" barely changes.
      The difference lies elsewhere, below:
""")
pause()

section("5b) The real difference: match_type (confidence tier)")
cur_c = defaultdict(int)
alt_c = defaultdict(int)
for t in cur_t.values():
    cur_c[t] += 1
for t in alt_t.values():
    alt_c[t] += 1
print(f"   {'match_type':20}{'CURRENT':>10}{'ALTERNATIVE':>13}")
for t in ("exact_normalized", "regional_variant", "fuzzy"):
    print(f"   {t:20}{cur_c[t]:>10,}{alt_c[t]:>13,}")
moved = [n for n, t in alt_t.items() if t == "exact_normalized" and cur_t.get(n) != "exact_normalized"]
explain(f"""

    → In the alternative the 'regional_variant' tier disappears and {len(moved):,} names
      move into the 'exact_normalized' tier. The README recommends:
        exact_normalized → merge AUTOMATICALLY
        regional_variant → only link (parent/child), do not merge
      So these names move from the "link" box into the "merge automatically" box.
""")
pause()

section("5c) Errors leaking into the 'merge automatically' tier")
explain("""
    In the alternative, each of these is ONE exact group, so it would be merged automatically:
""")
for k in ("discover", "visit", "bankof"):
    print(f"   key={k!r:12} → {alt_by_key.get(k, [])[:10]}")
explain("""

    * 'Discover' (credit card) + Discover Italy/Japan/Mexico (tourism) would be
      treated as the same 'account'.
    * 'Bank of America' would get the key 'bankof' ('america' is a region name).
      If 'Bank of Canada' were in the data, it would match it exactly.
    In the current design these are labeled 'regional_variant'. The error is still
    there, but in the tier that gets reviewed, not in the one that is merged automatically.

    10 random exact groups from the alternative that combine more than one
    compact key into a single group (these are regional_variant in the current design):
""")
mixed = [(k, v) for k, v in alt_by_key.items() if len({compact_key(n) for n in v}) > 1]
for k, v in random.Random(3).sample(mixed, 10):
    print(f"   key={k!r:22} ← {v[:5]}")
pause()

section("5d) What would --exact-only mode become?")
cur_exact_names = sum(len(c.names) for c in clusters if len(c.names) > 1)
alt_exact_names = sum(len(c.names) for c in alt_exact if len(c.names) > 1)
print(f"   names in exact groups: CURRENT {cur_exact_names:,}  |  ALTERNATIVE {alt_exact_names:,}")
explain("""
    → In the current design --exact-only means "only different spellings of the same
      account". In the alternative, regional accounts get mixed in too, and the safest
      mode can no longer be selected on its own.
""")
pause()

section("5e) Conclusion")
explain("""
    ALTERNATIVE pro : simpler code (no label dictionary, no anchor).
    ALTERNATIVE con : the distinction between "the same account" and "the same brand's
                      account in another country" is lost. Errors of the region rule leak
                      into the automatically merged tier. The key column becomes misleading.
    → The clusters are almost identical. On top of that, the current design keeps WHY
      each name matched and how reliable that match is.

    Still unsolved: typos ('Cineplex Pctures'). Those need string similarity
    →  step5_fuzzy.py
""")
