"""STEP 2 — Normalization: turning a name into a compact key, step by step.

Question: what exactly does dedup/normalize.py do, and why does the ORDER of the steps matter?
Run:  .venv/bin/python walkthrough/step2_normalize.py
      .venv/bin/python walkthrough/step2_normalize.py "Your Own Name Inc."
"""

import sys
import unicodedata

from _common import explain, pause, section, title

from dedup import normalize as N

title("STEP 2 — Normalization (dedup/normalize.py)")
explain("""
    tokenize(name) consists of 6 steps. Below we show the output of every step
    for each example name, so you can see which rule solves which problem.
""")


def trace(name: str) -> None:
    """Apply the steps inside normalize.tokenize one by one and print them."""
    print(f"\n   input: {name!r}")
    s1 = unicodedata.normalize("NFKC", name.translate(N._DROP_SYMBOLS))
    print(f"     1. drop ™®©℠ + NFKC              → {s1!r}")
    s2 = N.split_camel_case(s1)
    print(f"     2. split camelCase               → {s2!r}")
    s3 = N._AMPERSAND.sub(" and ", N._APOSTROPHES.sub("", s2))
    print(f"     3. drop apostrophes, &/+ → and   → {s3!r}")
    s4 = N.strip_accents(s3).casefold()
    print(f"     4. strip accents + casefold      → {s4!r}")
    s5 = [t for t in N._NON_ALNUM.split(s4) if t]
    print(f"     5. split on non-alphanumerics    → {s5}")
    start, end = N._boilerplate_span(s5)
    s6 = s5[start:end]
    print(f"     6. leading 'the'/trailing 'inc'  → {s6}")
    assert s6 == N.tokenize(name)
    print(f"     ⇒ normalize   = {N.normalize(name)!r}")
    print(f"     ⇒ compact_key = {N.compact_key(name)!r}")


if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
    for arg in sys.argv[1:]:
        if not arg.startswith("--"):
            trace(arg)
    sys.exit()

section("1) The example from the problem statement: handle vs display name")
for n in ["@benandjerrys", "Ben & Jerry's", "Ben & Jerry’s"]:
    trace(n)
explain("""

    KEY IDEA: handles have no spaces. If we also drop the spaces from the display
    name ('compact key'), both end up as the same string: 'benandjerrys'.
""")
pause()

section("2) Symbol + NFKC order: why must ™ be removed FIRST?")
explain("""
    NFKC turns the '™' character into the letters 'TM'. If we applied NFKC first:
""")
wrong = unicodedata.normalize("NFKC", "FUEL™")
print(f"     NFKC('FUEL™') = {wrong!r}   ✗  (the key would be 'fueltm' and would not match 'FUEL')")
trace("FUEL™")
trace("McDonald's®")
pause()

section("3) camelCase: must happen BEFORE lowercasing (afterwards the uppercase info is lost)")
for n in ["@BenJerryNordics", "@3MJapan", "@20thCenturyStudiosBrasil"]:
    trace(n)
explain("""

    '3M' and '2K' are not split (there is no rule to split on an uppercase letter after a digit).
    Splitting does not change the compact key, but the tokens are needed for region
    detection in step4 (so that 'Japan', 'Brasil' become separate tokens).
""")
pause()

section("4) Accents, suffixes, leading 'The'")
for n in ["L'Oréal París", "Penske System, Inc.", "The Home Depot", "@_loctiteglue"]:
    trace(n)
pause()

section("5) Edge cases")
for n in ["The Company", "🍭", "Tủ Lạnh Samsung"]:
    trace(n)
explain("""

    'The Company' is not reduced to an empty string (_boilerplate_span keeps at least 1 token).
    '🍭' gives an empty key → in step3 these names are NEVER grouped; otherwise all
    emoji names would become one giant cluster.

    To try your own names:
        .venv/bin/python walkthrough/step2_normalize.py "Ben&Jerry's UK Ltd"

    Next step: group names that share the same key →  step3_exact_grouping.py
""")
