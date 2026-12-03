"""Group advertiser names whose normalized keys are identical.

This is the first, high-precision matching stage: two names are considered
duplicates only if ``compact_key`` maps them to exactly the same string
(e.g. "@McDonalds", "McDonald's", "McDonald's Corporation", "McDonald's®").
A later fuzzy stage can merge these clusters further.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from dataclasses import dataclass

from dedup.normalize import compact_key, is_handle

MATCH_EXACT_NORMALIZED = "exact_normalized"


@dataclass
class Cluster:
    """A set of raw names believed to refer to the same advertiser."""

    key: str
    names: list[str]
    match_type: str = MATCH_EXACT_NORMALIZED

    @property
    def canonical_name(self) -> str:
        """The most presentable member, used as the cluster's display name."""
        return choose_canonical(self.names)


def choose_canonical(names: list[str]) -> str:
    """Pick the most presentable name from a group (see _canonical_rank)."""
    return min(names, key=_canonical_rank)


def _has_symbols(name: str) -> bool:
    """True if the name contains symbol characters such as ®, ™ or emoji."""
    return any(unicodedata.category(ch).startswith("S") for ch in name)


def _canonical_rank(name: str) -> tuple:
    """Sort key for choosing a canonical name; lower is better.

    Heuristic preference order:
      1. display names over handles ("McDonald's" over "@McDonalds")
      2. names without ®/™/emoji
      3. fewer letters/digits (drops suffixes such as "Inc." or "Official")
      4. names with spaces ("Jo Malone London" over "JoMaloneLondon")
      5. natural casing over all-lowercase or mostly-uppercase
         ("7-Eleven" over "7-ELEVEN" / "7-ELEVEn" / "7-eleven")
      6. more punctuation ("McDonald's" over "McDonalds", "L'Oréal" over "LOréal")
      7. alphabetical, so the result is deterministic
    """
    letters = [ch for ch in name if ch.isalpha()]
    uppercase_share = sum(ch.isupper() for ch in letters) / len(letters) if letters else 0
    unnatural_case = name == name.lower() or uppercase_share > 0.5
    alnum_len = sum(ch.isalnum() for ch in name)
    punctuation = sum(not ch.isalnum() and not ch.isspace() for ch in name)
    return (is_handle(name), _has_symbols(name), alnum_len, " " not in name,
            unnatural_case, -punctuation, name)


def group_exact(names: list[str]) -> list[Cluster]:
    """Group names by their normalized compact key.

    Every input name appears in exactly one returned cluster; names without
    duplicates form single-member clusters. Names whose key is empty (e.g.
    emoji-only names like "🍭") cannot be compared meaningfully and are
    always returned as their own single-member cluster.
    """
    by_key: dict[str, list[str]] = defaultdict(list)
    clusters: list[Cluster] = []

    for name in dict.fromkeys(names):  # drop exact repeats, keep input order
        key = compact_key(name)
        if key:
            by_key[key].append(name)
        else:
            clusters.append(Cluster(key="", names=[name]))

    clusters.extend(Cluster(key=k, names=v) for k, v in by_key.items())
    return clusters
