"""Name normalization for advertiser de-duplication.

The goal of this module is to map superficially different spellings of the
same advertiser onto the same string, e.g.

    "@benandjerrys"   -> compact key "benandjerrys"
    "Ben & Jerry's"   -> compact key "benandjerrys"
    "Ben & Jerry’s"   -> compact key "benandjerrys"

Two representations are produced:

* ``normalize(name)``   – lowercase, accent-free, space-separated tokens with
  legal-entity suffixes removed. Useful for token-based fuzzy matching later.
* ``compact_key(name)`` – the normalized form with all spaces removed. Platform
  handles (``@benandjerrys``) have no spaces, so this is the key that lets a
  handle match a display name exactly.

Only the Python standard library is used.
"""

from __future__ import annotations

import re
import unicodedata

# Symbols that carry no identity information. They must be removed *before*
# NFKC normalization, otherwise "™" becomes the letters "TM" ("FUEL™" -> "FUELTM").
_DROP_SYMBOLS = str.maketrans("", "", "™®©℠")

# All apostrophe-like characters are deleted (not replaced by a space) so that
# "Jerry's", "Jerry’s" and "Jerrys" all become "jerrys".
_APOSTROPHES = re.compile(r"[’'`´ʼ‘]")

# "&" and "+" are spelled out so "Ben & Jerry's" lines up with "benandjerrys".
_AMPERSAND = re.compile(r"\s*[&+]\s*")

# camelCase boundaries, used to split handles like "BenJerryNordics":
#   lower followed by Upper:                  "benJerry"  -> "ben Jerry"
#   Upper followed by Upper+lower (acronyms): "3MJapan"   -> "3M Japan"
# Digits followed by Upper are NOT split, so "3M" and "2K" stay intact.
_CAMEL_LOWER_UPPER = re.compile(r"(?<=[a-z])(?=[A-Z])")
_CAMEL_ACRONYM = re.compile(r"(?<=[A-Z])(?=[A-Z][a-z])")

# Anything that is not a letter or digit (in any script) becomes a separator.
# \w also matches "_", so underscores are handled explicitly.
_NON_ALNUM = re.compile(r"[\W_]+")

# Legal-entity / boilerplate tokens that are removed from the *end* of a name
# ("Penske System, Inc." -> "penske system"). Deliberately conservative: words
# like "group" or "systems" are kept because they often distinguish companies.
LEGAL_SUFFIXES = frozenset({
    "inc", "incorporated", "llc", "llp", "ltd", "limited", "corp",
    "corporation", "co", "company", "plc", "gmbh", "ag", "sa", "sas", "srl",
    "spa", "bv", "nv", "pty", "oy", "ab", "as", "kk", "official",
})

# Tokens removed from the *start* of a name ("The Home Depot" -> "home depot").
LEADING_STOPWORDS = frozenset({"the", "official"})


def strip_accents(text: str) -> str:
    """Remove diacritics from Latin characters ("España" -> "Espana").

    NFKD splits "ñ" into "n" + a combining tilde; combining marks are then
    dropped. Characters from other scripts (Japanese, Cyrillic, ...) have no
    such marks and pass through unchanged.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def split_camel_case(text: str) -> str:
    """Insert spaces at camelCase boundaries ("BenJerryNordics" -> "Ben Jerry Nordics")."""
    text = _CAMEL_LOWER_UPPER.sub(" ", text)
    return _CAMEL_ACRONYM.sub(" ", text)


def _boilerplate_span(tokens: list[str]) -> tuple[int, int]:
    """(start, end) of the tokens left after dropping leading stopwords and
    trailing legal suffixes.

    A name is never reduced to nothing: "The Company" stays as-is rather than
    becoming an empty string that would collide with every other empty name.
    """
    start, end = 0, len(tokens)
    while start < end - 1 and tokens[start] in LEADING_STOPWORDS:
        start += 1
    while end - 1 > start and tokens[end - 1] in LEGAL_SUFFIXES:
        end -= 1
    return start, end


def _cased_tokens(name: str) -> list[tuple[str, str, str]]:
    """Tokens of a name as (normalized, original casing, separator before it).

    Steps, in order (order matters, see comments above each regex):
      1. drop ™ ® © ℠ and apply NFKC (full-width chars, ligatures -> plain)
      2. split camelCase (must happen before lowercasing)
      3. remove apostrophes, spell out "&" / "+" as "and"
      4. strip accents and casefold ("ß" -> "ss")
      5. split on any non-alphanumeric run (also removes "@" and "_")
      6. remove leading "the"/"official" and trailing legal suffixes

    The original casing and the separator ("_" in "dyson_my", " " in
    "Visit Us") are kept for regional_base, which needs them to tell a region
    code from an ordinary word.
    """
    text = unicodedata.normalize("NFKC", name.translate(_DROP_SYMBOLS))
    text = split_camel_case(text)
    text = _APOSTROPHES.sub("", text)
    text = _AMPERSAND.sub(" and ", text)
    text = strip_accents(text)
    parts = _NON_ALNUM.split(text)
    # re.split with a capturing group would also return the separators; doing
    # it by position keeps the regex simple: parts and separators alternate.
    separators = [""] + _NON_ALNUM.findall(text)
    tokens = [(part.casefold(), part, sep) for part, sep in zip(parts, separators) if part]
    start, end = _boilerplate_span([t[0] for t in tokens])
    return tokens[start:end]


def tokenize(name: str) -> list[str]:
    """Return the normalized tokens of an advertiser name (see _cased_tokens)."""
    return [token for token, _, _ in _cased_tokens(name)]


def normalize(name: str) -> str:
    """Normalized, space-separated form of a name ("Ben & Jerry's Inc." -> "ben and jerrys")."""
    return " ".join(tokenize(name))


def compact_key(name: str) -> str:
    """Normalized form with spaces removed, used for exact grouping.

    This is what makes "@benandjerrys" and "Ben & Jerry's" collide.
    """
    return "".join(tokenize(name))


# Country / region / language markers that advertisers append to regional
# accounts ("Ben & Jerry's Canada", "@3MJapan", "Tempur-Pedic CDN").
# Short codes are only stripped when they are a separate token, because as a
# raw suffix they are too ambiguous ("campus" ends in "us").
# "co" and "sa" are also legal suffixes. That overlap is deliberate: at the very
# end of a name normalization already drops them, but in front of another
# marker they still need stripping ("Amazon.co.uk", "@PokemonCoJp").
REGION_CODES = frozenset({
    "us", "usa", "uk", "gb", "ca", "cdn", "cad", "au", "nz", "ie", "de", "fr",
    "es", "it", "nl", "be", "ch", "at", "se", "no", "dk", "fi", "pl", "pt",
    "br", "mx", "ar", "cl", "co", "pe", "jp", "kr", "cn", "hk", "tw", "in",
    "id", "ph", "sg", "my", "th", "vn", "tr", "za", "ae", "uae", "sa", "me",
    "eu", "mena", "apac", "emea", "latam", "anz", "en", "intl",
})
# Codes that are also common English words. Stripping them whenever they end a
# name turned "Visit Us", "Contact Us", "Sign In", "@LinkedIn" and "BetterMe"
# into regional accounts. They count as region markers only when written in
# capitals ("@PrimeVideoIT", "HelloFresh BE") or attached with punctuation
# ("dyson_my", "amazon.it", "@astepro_us"), which is how advertisers write them.
WORD_LIKE_REGION_CODES = frozenset({"us", "in", "me", "it", "my", "at", "be", "no", "id"})
# Full region names are long enough to be stripped from the end of a single
# token too, so all-lowercase handles like "@lorealcanada" also reduce to
# their base brand.
REGION_NAMES = frozenset({
    "canada", "america", "usa", "australia", "france", "deutschland",
    "germany", "espana", "spain", "italia", "italy", "nederland", "netherlands",
    "belgium", "belgique", "schweiz", "suisse", "austria", "osterreich",
    "sverige", "sweden", "norge", "norway", "danmark", "denmark", "suomi",
    "finland", "nordics", "nordic", "polska", "poland", "portugal", "brasil",
    "brazil", "mexico", "argentina", "chile", "colombia", "peru", "japan",
    "korea", "china", "india", "indonesia", "philippines", "singapore",
    "malaysia", "thailand", "vietnam", "turkiye", "turkey", "ireland",
    "uk", "europe", "asia", "global", "international", "latinoamerica",
    "arabia", "emirates", "africa", "southafrica", "newzealand", "nz",
})
_ALL_REGION_TOKENS = REGION_CODES | REGION_NAMES
# Longest first, so "southafrica" is preferred over "africa".
_GLUED_REGION_NAMES = sorted((r for r in REGION_NAMES if len(r) >= 5), key=len, reverse=True)
_MIN_BASE_LENGTH = 4


def regional_base(name: str) -> str | None:
    """Compact key of the name with trailing region markers removed.

    "Ben & Jerry's Canada" -> "benandjerrys",
    "@20thCenturyStudiosBrasil" -> "20thcenturystudios".
    Returns None if the name has no region marker, or if stripping it would
    leave a base too short to be meaningful ("Canada" alone, "AU Japan").
    """
    tokens = _cased_tokens(name)
    stripped = False

    # Strip whole trailing tokens: "tempur pedic cdn" -> "tempur pedic".
    while len(tokens) > 1 and _is_region_token(*tokens[-1]):
        tokens = tokens[:-1]
        stripped = True

    # Strip a long region name glued to the last token: "lorealcanada".
    words = [token for token, _, _ in tokens]
    if not stripped and words:
        last = words[-1]
        for region in _GLUED_REGION_NAMES:
            if last.endswith(region) and last != region:
                words[-1] = last[: -len(region)]
                stripped = True
                break

    base = "".join(words)
    return base if stripped and len(base) >= _MIN_BASE_LENGTH else None


def _is_region_token(token: str, cased: str, separator: str) -> bool:
    """True if a trailing token is a region marker (see WORD_LIKE_REGION_CODES)."""
    if token not in _ALL_REGION_TOKENS:
        return False
    if token not in WORD_LIKE_REGION_CODES:
        return True
    return cased.isupper() or separator.strip() != ""


def is_handle(name: str) -> bool:
    """True if the raw name looks like a social-media handle ("@3MJapan")."""
    return name.strip().startswith("@")
