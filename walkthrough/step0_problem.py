"""STEP 0 — Get to know the problem and the data.

Question: what do we have, what does a "duplicate" look like, why is it hard?
Run:  .venv/bin/python walkthrough/step0_problem.py
"""

from collections import Counter

from _common import explain, load_names, pause, section, table, title

title("STEP 0 — Problem and data")
explain("""
    Task (problem.md): take a list of advertiser names and find the names that
    probably belong to the SAME advertiser. Example: "Ben & Jerry's" on Facebook,
    "@benandjerrys" on Instagram. A perfect result is impossible; "good enough" is the goal.
""")

names = load_names()

section("1) How big is the data?")
print(f"   Number of rows         : {len(names):,}")
print(f"   Distinct strings       : {len(set(names)):,}")
explain("""
    → Every string is different. So there is not a single 'exact' copy;
      duplicates only exist as "similarly spelled" names.
""")
pause()

section("2) What do the names look like?")
handles = [n for n in names if n.startswith("@")]
non_ascii = [n for n in names if not n.isascii()]
no_alnum = [n for n in names if not any(c.isalnum() for c in n)]
print(f"   Starting with '@' (social media handle): {len(handles):,}  ({100*len(handles)/len(names):.0f}%)")
print(f"   Containing non-ASCII characters        : {len(non_ascii):,}")
print(f"   No letters/digits at all (emoji etc.)  : {len(no_alnum):,}  e.g.: {no_alnum[:5]}")
lengths = Counter(min(len(n) // 10 * 10, 60) for n in names)
print("\n   Length distribution:")
for bucket in sorted(lengths):
    label = f"{bucket}-{bucket+9}" if bucket < 60 else "60+"
    print(f"     {label:>6} chars: {lengths[bucket]:>6,}  " + "█" * (lengths[bucket] // 1500))
pause()

section("3) How many spellings does the same brand have? (rough substring search)")
explain("""
    Below, for a few brands, we list the names that contain that word.
    This is NOT an algorithm yet, just a way to see the shape of the problem.
""")
for needle in ["mcdonald", "ben & jerry", "benandjerr", "penske", "loreal", "l'oréal"]:
    hits = [n for n in names if needle in n.lower()]
    print(f"\n   '{needle}' → {len(hits)} names, first 12:")
    for h in hits[:12]:
        print(f"      {h!r}")
pause()

section("4) Kinds of difficulty — each one motivates a later step")
table([
    ("@McDonalds  vs  McDonald's", "handle vs display name", "Step 2 normalize (compact key)"),
    ("McDonald's vs McDonald’s", "straight vs curly apostrophe", "Step 2 normalize"),
    ("McDonald's®  /  FUEL™", "symbol", "Step 2 normalize"),
    ("Penske System, Inc.", "legal suffix (Inc, LLC)", "Step 2 normalize"),
    ("Ben & Jerry's Canada", "country/region account", "Step 4 regional"),
    ("Cineplex Pctures", "typo", "Step 5 fuzzy"),
    ("A~B, B~C ⇒ A,B,C", "chained merging", "Step 6 union-find"),
], headers=("example", "difficulty", "solved by"))

explain("""

    Next step: try the simplest thing (lowercase comparison) and see how
    far short it falls →  step1_naive_baseline.py
""")
