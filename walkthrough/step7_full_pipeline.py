"""STEP 7 — Full pipeline: CLI, output file, evaluation sample, tests.

Question: How does a user run this tool, what do they see in the output, how much can they trust the result?
Run:      .venv/bin/python walkthrough/step7_full_pipeline.py
Outputs:  walkthrough/output/duplicates*.csv, walkthrough/output/review_sample.csv
"""

import csv
import random
import subprocess
import sys
from collections import Counter, defaultdict

from _common import DATA, OUT_DIR, ROOT, explain, pause, section, table, timer, title

title("STEP 7 — Full pipeline (python -m dedup)")
OUT_DIR.mkdir(exist_ok=True)


def run_cli(out_name, *extra):
    out = OUT_DIR / out_name
    cmd = [sys.executable, "-m", "dedup", str(DATA), "-o", str(out), *extra]
    print(f"\n   $ python -m dedup brandnames.csv -o walkthrough/output/{out_name} {' '.join(extra)}")
    with timer("duration"):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
    print("   " + r.stderr.strip())
    return out


section("1) Run in three different modes")
explain("""
    --exact-only         : step3 only (highest precision)
    (default)            : step3 + step4 + step5 (threshold 92)
    --fuzzy-threshold 95 : more cautious fuzzy
""")
run_cli("duplicates_exact_only.csv", "--exact-only")
main = run_cli("duplicates.csv")
run_cli("duplicates_t95.csv", "--fuzzy-threshold", "95")
pause()

with open(main, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

section("2) First rows of the output file")
table([(r["cluster_id"], r["cluster_size"], r["canonical_name"], r["name"], r["match_type"], r["score"])
       for r in rows[:12]],
      headers=("id", "size", "canonical", "name", "match_type", "score"), max_width=26)
pause()

section("3) Confidence tiers")
c = Counter(r["match_type"] for r in rows)
table([
    ("exact_normalized", f"{c['exact_normalized']:,}", "can be merged automatically"),
    ("regional_variant", f"{c['regional_variant']:,}", "parent/child link, not a merge"),
    ("fuzzy", f"{c['fuzzy']:,}", "human review (review queue)"),
], headers=("match_type", "names", "README recommendation"))
pause()

section("4) Build a manual evaluation sample")
explain("""
    The precision figures in the README (25/25, 50/50, 38/40) came from labeling
    a sample like this by hand. Open the file and write y/n in the 'correct' column.
""")
rng = random.Random(1)
by_type = defaultdict(list)
for r in rows:
    if r["match_type"] != "exact_normalized":
        by_type[r["match_type"]].append(r)
exact_clusters = defaultdict(list)
for r in rows:
    exact_clusters[(r["cluster_id"], r["key"])].append(r["name"])
exact_groups = [v for v in exact_clusters.values() if len(v) > 1]

sample_path = OUT_DIR / "review_sample.csv"
with open(sample_path, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["match_type", "name", "linked_to", "score", "correct"])
    for g in rng.sample(exact_groups, 25):
        w.writerow(["exact_normalized", g[0], " | ".join(g[1:4]), 100, ""])
    for t in ("regional_variant", "fuzzy"):
        for r in rng.sample(by_type[t], 40):
            w.writerow([t, r["name"], r["matched_to"], r["score"], ""])
print(f"   written: {sample_path.relative_to(ROOT)}")
print("\n   10 of the fuzzy samples:")
for r in rng.sample(by_type["fuzzy"], 10):
    print(f"      {float(r['score']):5.1f}  {r['name']!r:36} → {r['matched_to']!r}")
pause()

section("5) Unit tests")
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"],
                   cwd=ROOT, capture_output=True, text=True)
print("   " + r.stderr.strip().splitlines()[-3] + "  " + r.stderr.strip().splitlines()[-1])
explain("""

    Done. A summary of the story is in walkthrough/README.md.
""")
