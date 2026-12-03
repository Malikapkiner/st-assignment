"""STEP 6 — Union-find: turning links into final clusters.

Question: How do links A~B and B~C become a single cluster? What does each stage add?
          Where can chaining (transitivity) do harm?
Run:  .venv/bin/python walkthrough/step6_union_find.py
"""

from collections import Counter

from _common import explain, load_names, pause, section, table, timer, title

from dedup.clustering import UnionFind, merge_clusters
from dedup.grouping import group_exact
from dedup.matching import fuzzy_edges, regional_edges

title("STEP 6 — Union-find (dedup/clustering.py)")

section("1) Toy example")
labels = ["Ben&Jerry's", "B&J Canada", "B&J France", "Penske", "pensketruck"]
uf = UnionFind(len(labels))
print("   initial parent:", uf.parent)
for a, b in [(0, 1), (0, 2)]:
    uf.union(a, b)
    print(f"   union({labels[a]!r}, {labels[b]!r}) → parent={uf.parent}")
groups = {}
for i, lab in enumerate(labels):
    groups.setdefault(uf.find(i), []).append(lab)
print("   result:", list(groups.values()))
explain("""
    There is NO DIRECT link between Canada and France; both lead to the same root
    because both are linked to Ben&Jerry's. find() points the nodes on the path
    to their grandparent (path halving) → later lookups are fast.
""")
pause()

names = load_names()
with timer("exact + regional + fuzzy"):
    exact = group_exact(names)
    reg = regional_edges(exact)
    fz = fuzzy_edges(exact)


def stats(edges):
    merged = merge_clusters(exact, edges)
    d = [m for m in merged if len(m.members) > 1]
    return merged, len(merged), len(d), sum(len(m.members) for m in d)


section("2) Contribution of each stage (the numbers in the README come from here)")
rows = []
for label, edges in [("exact only", []), ("+ regional", reg), ("+ regional + fuzzy", reg + fz)]:
    merged, total, n_dup, n_names = stats(edges)
    rows.append((label, f"{len(edges):,}", f"{total:,}", f"{n_dup:,}", f"{n_names:,}"))
table(rows, headers=("stage", "links", "advertisers", "dup clusters", "names in dups"))
explain("""
    → Regional and fuzzy links lower the cluster count (by merging) and raise the
      number of names in duplicates. Exact groups shrink in number as they merge with each other.
""")
pause()

final = merged
dups = sorted((m for m in final if len(m.members) > 1), key=lambda m: -len(m.members))

section("3) match_type distribution (how each name entered its cluster)")
mt = Counter(mem.match_type for m in dups for mem in m.members)
for k, v in mt.most_common():
    print(f"   {k:18} {v:>7,} names")
pause()

section("4) Inside one cluster: Ben & Jerry's")
bj = next(m for m in dups if any(mem.key == "benandjerrys" for mem in m.members))
print(f"   canonical: {bj.canonical_name!r}, {len(bj.members)} names")
table([(m.name, m.key, m.match_type, f"{m.score:.1f}", m.matched_to)
       for m in sorted(bj.members, key=lambda m: m.key)][:20],
      headers=("name", "key", "match_type", "score", "matched_to"), max_width=28)
explain("""

    Note: regional_variant scores look LOW ('gerber' vs 'gerbercanada' 66.7)
    but these are among the most reliable matches. Use match_type, not score,
    as the confidence signal (emphasized in the README).
""")
pause()

section("5) The 10 largest clusters — any chaining?")
for m in dups[:10]:
    c = Counter(mem.match_type for mem in m.members)
    print(f"   {len(m.members):>4}  {m.canonical_name!r:30} {dict(c)}")
explain("""
    Union-find has no limit on cluster diameter: if A~B and B~C then A~C,
    even if A and C look nothing alike. Check large clusters by hand.
    Improvement idea: also check a new member against the cluster's canonical name.

    Last step: run everything through the CLI and inspect the output file →  step7_full_pipeline.py
""")
