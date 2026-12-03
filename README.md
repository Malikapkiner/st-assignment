# Advertiser De-duplication

Finds advertiser names that probably refer to the same advertiser, such as
`Ben & Jerry's` on Facebook and `@benandjerrys` on Instagram.

On the provided `brandnames.csv` (132,217 names, all distinct strings), the
tool groups **52,544 names into 15,952 duplicate clusters**. That reduces the
list to **95,625 distinct advertisers** in about 4 seconds on a laptop.

---

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt          # rapidfuzz

.venv/bin/python -m dedup brandnames.csv -o duplicates.csv
.venv/bin/python -m dedup brandnames.csv -o duplicates.csv --exact-only        # highest precision
.venv/bin/python -m dedup brandnames.csv -o duplicates.csv --fuzzy-threshold 95
.venv/bin/python -m dedup brandnames.csv -o duplicates.csv --links links.csv     # one row per link, for review
.venv/bin/python -m dedup brandnames.csv -o duplicates.csv --reject rejected.csv # ignore links a reviewer rejected

.venv/bin/python -m unittest discover tests         # 74 tests
```

The input is a CSV with one name per row, read from the first column. Rows with
commas or escaped quotes, such as `"Babies""R""Us"`, are handled.

## Output

`duplicates.csv` has one row per name and contains only clusters with two or
more names. Clusters are sorted largest first.

| column | meaning |
|---|---|
| `cluster_id` | Names with the same id are believed to be the same advertiser. |
| `cluster_size` | Number of names in the cluster. |
| `canonical_name` | Suggested display name for the cluster, chosen by a heuristic. |
| `name` | The raw input name. |
| `key` | The normalized key. Names with the same key are exact matches of each other. |
| `match_type` | How this name's key group joined the cluster: `exact_normalized` (the group holding the canonical name), `regional_variant` or `fuzzy`. |
| `score` | Similarity of this key to `matched_to`, from 0 to 100 (rapidfuzz `ratio`). |
| `matched_to` | Canonical name of the group one step closer to the canonical name. Following `matched_to` from any row ends at the canonical group. |

Example:

```
cluster_id,cluster_size,canonical_name,name,key,match_type,score,matched_to
3,87,McDonald's,@McDonalds,mcdonalds,exact_normalized,100.0,
3,87,McDonald's,McDonald's Corporation,mcdonalds,exact_normalized,100.0,
3,87,McDonald's,McDonald’s 🇨🇦,mcdonalds,exact_normalized,100.0,
3,87,McDonald's,McDonaldsAU,mcdonaldsau,regional_variant,90.0,McDonald's
3,87,McDonald's,McDonaldsArgentina,mcdonaldsargentina,regional_variant,66.7,McDonald's
...
```

`--links links.csv` additionally writes every link between two key groups as
its own row (`cluster_id, match_type, score, name_a, key_a, name_b, key_b`),
fuzzy links first. The cluster file labels each name with only one link, so
this file is the one to review. Rows copied into a file passed as
`--reject` are dropped before merging, and the clusters are rebuilt without
them.

**Use `match_type` as the confidence signal, not `score`.** For regional
variants the score is low by construction (`Gerber` vs `Gerber Canada` scores
66.7), even though these are among the most reliable matches.

---

## Approach

The pipeline has four stages. Each stage is a small module.

```
names ─► 1. normalize ─► 2. exact grouping ─► 3. link groups ─► 4. union-find ─► clusters
          normalize.py    grouping.py          matching.py       clustering.py
```

### 1. Normalization (`dedup/normalize.py`, standard library only)

Each name becomes a list of tokens, and the tokens are joined into a
**compact key** without spaces:

| step | example |
|---|---|
| drop `™ ® © ℠` *before* NFKC (otherwise `™` becomes the letters "TM") | `FUEL™` → `FUEL` |
| split camelCase, but keep `3M` and `2K` intact | `@BenJerryNordics` → `Ben Jerry Nordics` |
| delete apostrophes; `&` and `+` → `and` | `Ben & Jerry’s` → `Ben and Jerrys` |
| strip accents, casefold | `L'Oréal París` → `loreal paris` |
| any non-alphanumeric run becomes a separator (`@ _ - . ,`) | `@_loctiteglue` → `loctiteglue` |
| drop a leading `the`/`official` and trailing legal suffixes (`inc llc ltd gmbh corp …`) | `Penske System, Inc.` → `penske system` |

The compact key is the main idea. Handles have no spaces, so removing spaces
from display names lets `@benandjerrys` and `Ben & Jerry's` meet at
`benandjerrys`.

### 2. Exact grouping (`dedup/grouping.py`)

Names with identical compact keys form a group. This stage alone finds
17,740 clusters. It is very precise: a random sample of 25 groups was 25/25
correct.

Names that normalize to an empty key, such as `🍭` or `🅹🅴🆂🆂 🅻🆄🅲🅺`, are never
grouped. Otherwise every emoji-only name would collapse into one cluster.

The canonical name is chosen with these preferences, in order:

1. a display name over a handle
2. no `®`/emoji
3. fewer letters, so legal suffixes are avoided
4. has spaces
5. natural casing
6. keeps apostrophes

For example, this picks `McDonald's` over `@McDonalds`,
`McDonald's Corporation` and `McDonalds`.

### 3. Linking groups (`dedup/matching.py`, uses rapidfuzz)

Two kinds of links connect exact groups:

* **Regional variants.** Trailing country or language markers are removed and
  groups that share the resulting base are linked:
  `Ben & Jerry's Canada` → `benandjerrys`, `lorealparisfrance` → `lorealparis`.
  The base account does not need to exist: `Disney Store UK` ~ `Disney Store FR`.
  Two-letter codes (`uk`, `de`, `au`) are removed only when they are a separate
  token, because as raw suffixes they are ambiguous (`campus`, `bonus`).
  Codes that are also English words (`us`, `in`, `me`, `it`, `my`, `at`, `be`,
  `no`, `id`) count only when written in capitals (`@PrimeVideoIT`,
  `HelloFresh BE`) or attached with punctuation (`dyson_my`, `amazon.it`).
  Otherwise `Visit Us`, `Sign In`, `@LinkedIn` and `BetterMe` would look like
  regional accounts. The cost: a few title-case handles such as
  `@UniversalpicturesIt` are no longer recognized as regional.
* **Fuzzy matches.** Keys with `fuzz.ratio ≥ 92` are linked
  (`Cineplex Pctures` ~ `cineplexpictures`, `Red Baron Pizza` ~ `@redbaronpizzas`).
  Three guards keep this precise:
  * **Blocking:** only keys that share their first 3 characters are compared.
    Comparing all pairs took about 60 seconds, and it produced matches that
    share only a generic ending (`pwcdeutschland` ~ `wowdeutschland`).
  * **Digit guard:** keys whose numbers differ never match
    (`videoaduploadchannelfor2237…` vs `…2323…`, `Galaxy S24` vs `S25`).
  * **Minimum length 9:** below that, one edit often means a different
    company (`citbank` ~ `citibank`, `paypalde` ~ `paypaldev`).

The threshold (92) and minimum length (9) were chosen by reading samples of
pairs in score bands 85–88, 88–92, 92–95 and 95+. See the evaluation below.

#### Why regional variants are links, not part of the key

A simpler design would remove region markers during normalization, so that
`Ben & Jerry's Canada` gets the key `benandjerrys` and joins `Ben & Jerry's`
already in exact grouping. I ran both designs end to end
(`walkthrough/step4_regional.py`):

| | current (regional links) | region removed from the key |
|---|---|---|
| duplicate clusters | 15,952 | 16,116 |
| names in duplicate clusters | 52,544 | 51,679 |
| `exact_normalized` names | 35,675 | 49,028 |
| `regional_variant` names | 14,430 | 0 |

95% of the clusters are identical, so the simpler design finds almost the same
duplicates. What it loses is the information about *why* names were matched:

* **The confidence tiers merge.** 13,617 names move from `regional_variant`
  to `exact_normalized`, the tier I recommend merging automatically (see
  below). "The same account spelled differently" and "the same brand's account
  in another country" can no longer be told apart.
* **Errors of the region rule become exact matches.** `Discover` (the credit
  card) and `Discover Italy` / `Discover Japan` (tourism) would share the key
  `discover`. `Bank of America` would get the key `bankof`, because `america`
  is a region word. With links, these mistakes stay in the tier that gets
  reviewed.
* **`--exact-only` loses its meaning.** It would include regional accounts
  (48,284 names instead of 43,289), so the safest mode could no longer be run
  on its own.
* **The `key` column becomes misleading,** because it no longer reflects the
  name as written.

Keeping the region step as edges costs a little more code (an index of groups
by regional base in `matching.py`; union-find is needed for fuzzy links
anyway) and keeps every match explainable.

### 4. Merging (`dedup/clustering.py`)

Links are merged with union-find, so if A~B and B~C then A, B and C form one
cluster. This is what joins `Ben & Jerry's Canada` and `Ben & Jerry's France`
through `Ben & Jerry's`. Each output row records the link on its group's
path to the canonical group (found by breadth-first search from that group,
preferring regional links over fuzzy ones). So the canonical group is always
`exact_normalized`, a regional account of a brand is `regional_variant` even
if it also has a fuzzy link, and a reviewer can follow `matched_to` back to
the canonical name.

---

## How well does it work?

### Measured on brandnames.csv

| | names in duplicate clusters | sampled precision* |
|---|---|---|
| exact (normalized key) | 35,675 | 25 / 25 groups |
| regional variant | 14,430 | 50 / 50 links |
| fuzzy | 2,439 | 38 / 40 links same brand (2 wrong); about 7 of the 38 join different regions or locations of one brand |
| **total** | **52,544** (15,952 clusters) | |

\* *I labelled small random samples by hand. These numbers are indicators,
not statistically solid estimates (one labeller, n = 25–50 per type).* I did
not measure recall, because that needs a labelled set of true duplicates,
which I do not have.

### Where it shines

* **Handle vs display name.** This is the case from the problem statement,
  and it works without any fuzzy logic: `@McDonalds` ~ `McDonald's` ~
  `McDonald's®` ~ `McDonald’s 🇨🇦`.
* **Spelling and formatting noise.** Curly vs straight apostrophes, `&` vs
  `and`, accents (`Tủ Lạnh Samsung` / `Tủ lạnh Samsung`), casing, ®/™ and
  legal suffixes.
* **Regional accounts.** It finds the brand families advertisers actually use:
  L'Oréal Paris (108 names), Samsung (91), McDonald's (87), Prime Video (87),
  each made of real per-country accounts.
* **Explainable output.** Every row says *why* it is in the cluster. The
  `match_type` column lets a consumer accept only the tiers they trust.
* **Fast and simple.** About 3 seconds for 132k names, one dependency, and
  about 770 lines of code including docstrings and comments.

### Where it falls short

**False positives (wrongly merged):**
* **Different entities one letter apart:** `New York Mets on Fanatics` ~
  `New York Jets on Fanatics`, `Glad Canada` ~ `gladecanada`. Character
  similarity cannot tell a typo from a different brand.
* **Generic regional bases:** `Visit Thailand` and `Visit Turkey` both reduce
  to the base `visit` and end up in one cluster, which joins two different
  tourism boards. `Discover` (the credit card) and `Discover Italy` (tourism)
  are joined the same way. Any common word followed by a country name can be
  joined this way. A stop-list of generic bases or a minimum base
  "distinctiveness" would fix it (see next steps).
* **Transitive chaining:** union-find has no limit on cluster diameter. A~B
  and B~C will merge A and C even if they are unrelated. In this dataset the
  large clusters I inspected are real brand families, but nothing *enforces*
  that.
* **Fuzzy matching also joins regional accounts** (`redbullaustria` ~
  `Red Bull Australia`, `islandrecordsuk` ~ `islandrecords`, where the code is
  glued on in lowercase and so is not recognized). When a group has no
  regional link it is labelled `fuzzy`, so this tier contains some regional
  accounts. That errs on the safe side: they get reviewed, not auto-merged.

**False negatives (missed):**
* **Abbreviations and acronyms:** `P&G` and `Procter & Gamble` stay separate
  clusters.
* **Dropped words:** `@BenJerryNordics` (base `benjerry`) does not reach
  `Ben & Jerry's` (`benandjerrys`).
* **Brand plus product or descriptor:** `Penske` ~ `pensketruck` is not
  linked. This is the problem statement's own ambiguous example, and I think
  staying conservative is the right default there.
* **Short brands with typos** (keys under 9 characters) are never
  fuzzy-matched, for example `epicgame` vs `Epic Games`.
* **Different scripts or transliterations:** `centrepoint` vs `سنتربوينت`,
  Japanese or Cyrillic names vs their Latin spelling.
* **Regions not in the list,** and regional prefixes (`augodaddy`).

**Input data issues the tool does not address:**
* Many rows are not advertisers at all: ad copy (`Free trial`,
  `In Theaters Friday.`), people's names and product titles. The tool groups
  them correctly as strings (`Don't miss out!` ~ `Don't miss out`), but they
  add noise to the output.
* Emoji-only names (11 of them) produce no key and are never grouped.
* The canonical name is a heuristic. Every spelling appears once in the input,
  so there is no frequency signal, and `L'Oreal Paris` is chosen over
  `L'Oréal Paris`. Clusters made only of handles get a handle-like name
  (`AmericanPublicU`).

### Should it run automatically on the database?

**Not fully.** I would trust it in tiers:

| tier | recommendation |
|---|---|
| `exact_normalized` | **Safe to auto-merge.** The rules are deterministic and easy to audit, and I found no errors in the sample. |
| `regional_variant` | **Auto-link, don't merge.** The matches are reliable, but whether "Ben & Jerry's Canada" *is* "Ben & Jerry's" is a business decision. I would store a parent/child relationship rather than collapse the records. |
| `fuzzy` | **Human review.** About 5% of sampled links were wrong, and a wrong merge in a production advertiser table is far more costly than a missed duplicate. These links should go into a review queue: `--links` exports them one per row, and rejected rows fed back with `--reject` keep the two groups apart. |

A wrong merge corrupts reporting for two advertisers and is hard to undo. A
missed duplicate just stays a duplicate. Any automation should therefore lean
toward precision, keep an audit log of merges, and be reversible.

---

## What I would do next, with more time

1. **Build a labelled evaluation set** (a few hundred pairs, including true
   non-matches) to measure precision *and* recall per tier and to tune the
   threshold properly. This is the most important next step: every other
   change should be measured against it.
2. **Bound cluster growth:** check each new member against the cluster's
   canonical name, not only against its neighbour, so chains cannot form. A
   lighter option is to flag clusters above a certain size or diameter for
   review.
3. **Filter non-advertiser rows** (ad copy, people's names) before matching,
   using simple features (verb phrases, length, punctuation) or a small
   classifier.
4. **Handle acronyms:** match initials (`P&G` ↔ `Procter & Gamble`) and
   connector words that a handle may have dropped (`benjerry` vs
   `benandjerrys`).
5. **Use more signals than the name:** platform, landing-page domain, app
   store developer ID, logo hash. Two accounts linking to `benjerry.com` are
   much stronger evidence than any string metric, and this is probably where
   the biggest accuracy gain is.
6. **Multilingual or transliteration matching** with character-level
   embeddings or a transliteration library, for names in other scripts.
7. **Weight tokens by frequency** (TF-IDF), so that rare tokens (`penske`)
   count more than common ones (`store`, `official`, `canada`). This would
   also allow brand-plus-descriptor matches with less risk, and could reject
   regional bases that are common words (`visit`, `shop`).
8. **Scale:** the prefix blocking is enough here. For millions of names I
   would switch to sorted-neighbourhood or MinHash/LSH blocking, so the run
   stays close to linear.

---

## Project layout

```
dedup/
  normalize.py    name -> tokens / compact key / regional base  (stdlib only)
  grouping.py     exact-key clusters, canonical name choice
  matching.py     regional + fuzzy links between clusters        (rapidfuzz)
  clustering.py   union-find merge, per-name match explanation
  __main__.py     CLI: read CSV, run pipeline, write CSV
tests/            unit tests for each stage (python -m unittest discover tests)
requirements.txt  rapidfuzz
```

## Third-party code and AI assistance

* **rapidfuzz** (MIT) computes string similarity. `fuzz.ratio` is a
  normalized Indel similarity:
  `100 × (1 − edits / (len(a) + len(b)))`, where only insertions and
  deletions count as edits. `process.extract` scores one key against a list
  and returns all matches above a cutoff.
* **AI assistance:** this solution was developed with an AI coding assistant
  (Claude Code). It drafted code, analysis scripts and parts of this README,
  and I reviewed, ran and tested all of it. In particular, the threshold and
  minimum-length choices are based on output samples that I inspected, not on
  generated reasoning. The union-find in `clustering.py` is the standard
  textbook structure with path halving: `find` walks up to the root,
  re-pointing each node to its grandparent so later lookups are faster.
