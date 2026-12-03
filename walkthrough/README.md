# Walkthrough: how we arrived at this solution, step by step

This folder does **not modify** the `dedup/` package. It imports the package,
runs each stage separately and prints the intermediate results. Each step
answers two questions: **what did we do** and **why did we need the next step**.

## Running

Run the commands from the repo root:

```bash
.venv/bin/python walkthrough/step0_problem.py        # a single step (waits for [Enter] between sections)
.venv/bin/python walkthrough/step3_exact_grouping.py --no-pause

./walkthrough/run_all.sh                 # all steps in order
./walkthrough/run_all.sh --no-pause      # without pausing
./walkthrough/run_all.sh 4 6             # only step4..step6

.venv/bin/python walkthrough/step2_normalize.py "Ben&Jerry's UK Ltd"   # try your own name
.venv/bin/python walkthrough/step5_fuzzy.py --allpairs                 # blocking analysis on the full data (~3 min)
```

## The story

| step | script | what it does | result | why we moved on |
|---|---|---|---|---|
| 0 | `step0_problem.py` | Get to know the data: 132k names, all distinct strings, handles, emoji | Duplicates exist only as "similar spellings" | We need to start with something simple |
| 1 | `step1_naive_baseline.py` | Make the key smarter step by step: raw → lowercase → no punctuation → `compact_key` | 0 → 6.2k → 17.2k → 17.7k groups | We need to understand, one by one, the rules that make the difference |
| 2 | `step2_normalize.py` | Show the 6 steps of `tokenize` on every example | `@benandjerrys` = `Ben & Jerry's` = `benandjerrys` | Every name now has a key; time to group |
| 3 | `step3_exact_grouping.py` | Same key → same group, choosing the canonical name | 17,740 groups, 43,289 names, very high precision | `Ben & Jerry's Canada` and typos are still separate |
| 4 | `step4_regional.py` | Strip the trailing country/region suffix, link the ones that share a base | +8,827 links | Typos are still separate |
| 5 | `step5_fuzzy.py` | `fuzz.ratio`; the data behind blocking, threshold 92, min length 9 and the digit guard | +3,355 links | Links need to be turned into clusters |
| 6 | `step6_union_find.py` | Merging with union-find, contribution of each stage, chaining risk | 15,950 clusters, 52,559 names | Hand it to the user as a file |
| 7 | `step7_full_pipeline.py` | Run the CLI in 3 modes, confidence tiers, manual review sample, tests | `output/*.csv` | — |

## "Decision points" to watch at each step

* **Step 2:** `™` must be removed *before* NFKC (otherwise it becomes the letters `TM`).
  camelCase splitting must happen *before* lowercasing.
* **Step 3:** Empty keys (emoji-only names) are never grouped.
* **Step 4:** 2-letter region codes are removed only when they are a separate token (`campus` ≠ `camp + us`).
  Known error: `Visit Thailand` ~ `Visit Turkey` (generic base).
* **Step 5:** Pick the threshold by reading samples from score bands. For short keys,
  a single-letter difference usually means a different company. A different number means a different product.
  Blocking gains speed and precision but loses some real matches.
* **Step 6:** The confidence signal is `match_type`, not `score`. Union-find does not limit
  cluster diameter.
* **Step 7:** exact → merge automatically, regional → create a parent/child link,
  fuzzy → send for human review.

The files produced by Step 7 are written to `walkthrough/output/` and are not added to git.
