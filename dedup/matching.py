"""Find links ("edges") between exact-match clusters.

Exact grouping (see grouping.py) only joins names whose normalized keys are
identical. This module proposes additional links between those clusters:

* regional variants – names that are identical once a trailing country /
  language marker is removed ("Ben & Jerry's Canada" ~ "Ben & Jerry's",
  "Disney Store UK" ~ "Disney Store FR").
* fuzzy matches     – keys that are almost identical, e.g. typos or small
  spelling differences ("familyhotels" ~ "familyhotles"), scored with
  rapidfuzz's normalized Indel similarity (``fuzz.ratio``, 0-100).

Links are only proposals; clustering.merge_clusters turns them into final
clusters.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from dedup.grouping import Cluster
from dedup.normalize import regional_base

MATCH_REGIONAL = "regional_variant"
MATCH_FUZZY = "fuzzy"

# Tuned by sampling pairs on brandnames.csv: at >= 92 most pairs are true
# variants; between 85 and 92 unrelated pairs such as
# "startcreating" ~ "startscreaming" become common.
DEFAULT_FUZZY_THRESHOLD = 92.0

# Keys shorter than this are not fuzzy-matched. On short keys a single edit
# already scores ~94, and about half of such pairs in a manual sample were
# different advertisers ("paypalde" ~ "paypaldev", "citbank" ~ "citibank",
# "bandai" ~ "bandaid"). The cost is missing short typos ("epicgame").
MIN_FUZZY_KEY_LENGTH = 9

# Candidate pairs must share their first characters ("blocking"). This keeps
# the comparison count manageable (all-pairs on ~107k keys takes about a
# minute) and removes pairs that only share a generic ending, such as
# "pwcdeutschland" ~ "wowdeutschland".
BLOCK_PREFIX_LENGTH = 3

_DIGITS = re.compile(r"\d+")


@dataclass(frozen=True)
class Edge:
    """A proposed link between two clusters, identified by list index."""

    a: int
    b: int
    match_type: str
    score: float


def regional_edges(clusters: list[Cluster]) -> list[Edge]:
    """Link clusters whose names reduce to the same base after region removal.

    Each cluster is registered under its own key and under the regional base
    of each of its names. Clusters registered under the same base are linked,
    which connects a base brand to its regional accounts ("benandjerrys" <-
    "Ben & Jerry's Canada") and regional siblings to each other even when the
    base account itself is missing ("Disney Store UK" ~ "Disney Store FR").
    """
    by_base: dict[str, set[int]] = defaultdict(set)
    for idx, cluster in enumerate(clusters):
        if not cluster.key:
            continue
        by_base[cluster.key].add(idx)
        for name in cluster.names:
            base = regional_base(name)
            if base:
                by_base[base].add(idx)
    # "benandjerrys":       {5, 12}, 
    # "benandjerryscanada": {12},     

    #choosing an anchor
    edges = []
    for base, members in by_base.items():
        if len(members) < 2:
            continue
        sorted_members = sorted(members)

        # Pick the anchor: the cluster whose key is exactly the base name
        # (the main brand account). If there is none, use the first cluster.
        anchor = sorted_members[0]
        for member in sorted_members:
            if clusters[member].key == base:
                anchor = member
                break

        # Link every other member to the anchor (a star shape) instead of
        # linking every pair: union-find only needs the clusters connected.
        for other in sorted_members:
            if other == anchor:
                continue
            score = fuzz.ratio(clusters[anchor].key, clusters[other].key)
            edges.append(Edge(anchor, other, MATCH_REGIONAL, score))
    return edges


def fuzzy_edges(clusters: list[Cluster], threshold: float = DEFAULT_FUZZY_THRESHOLD) -> list[Edge]:
    """Link clusters whose keys have a fuzz.ratio score >= threshold.

    Only keys sharing a BLOCK_PREFIX_LENGTH-character prefix are compared,
    and pairs whose numbers differ are rejected ("Galaxy S24" vs "Galaxy S25",
    "store 59" vs "store 90") because a different number usually means a
    different product, location or account.
    """
    # Put clusters into blocks by the first letters of their key. Only
    # clusters in the same block are compared. Short keys are skipped.
    blocks: dict[str, list[int]] = defaultdict(list)
    for idx, cluster in enumerate(clusters):
        if len(cluster.key) >= MIN_FUZZY_KEY_LENGTH:
            prefix = cluster.key[:BLOCK_PREFIX_LENGTH]
            blocks[prefix].append(idx)
    # "int": [3, 8, 15]

    edges = []
    for members in blocks.values():
        for position, idx in enumerate(members):
            key = clusters[idx].key

            # Compare only with the members after this one, so every pair is
            # scored once.
            later_members = members[position + 1:]
            later_keys = [clusters[other].key for other in later_members]

            # Each match is (matched key, score, its position in later_keys).
            matches = process.extract(
                key, later_keys, scorer=fuzz.ratio,
                score_cutoff=threshold, limit=None,
            )
            # [("internationalhotels2", 97.4, 2),
            # ("internationlhotels",   97.3, 0)]
            for other_key, score, later_position in matches:
                other = later_members[later_position]
                if _has_same_numbers(key, other_key):
                    edges.append(Edge(idx, other, MATCH_FUZZY, score))
    return edges


def _has_same_numbers(first_key: str, second_key: str) -> bool:
    """True if both keys contain the same numbers, e.g. "s24" vs "s25" is False."""
    return _DIGITS.findall(first_key) == _DIGITS.findall(second_key)
