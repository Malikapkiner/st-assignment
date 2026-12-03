"""Merge exact-match clusters into final advertiser clusters using edges.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

from dedup.grouping import MATCH_EXACT_NORMALIZED, Cluster, choose_canonical
from dedup.matching import MATCH_FUZZY, MATCH_REGIONAL, Edge
from dedup.normalize import is_handle, regional_base


@dataclass
class Member:
    """One raw name in a final cluster, with how it was attached.

    ``match_type``/``score``/``matched_to`` describe the link that connects
    this name's exact-match group towards the cluster's canonical group. The
    canonical group itself is "exact_normalized" with an empty ``matched_to``.
    """

    name: str
    key: str
    match_type: str
    score: float
    matched_to: str


@dataclass
class MergedCluster:
    members: list[Member]
    canonical_name: str


class UnionFind:
    """Minimal disjoint-set with path halving (no union by rank).

    Path halving alone keeps find() fast enough here: the whole merge of
    ~12k links runs in milliseconds.
    """

    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # point to grandparent
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        self.parent[self.find(a)] = self.find(b)


def merge_clusters(clusters: list[Cluster], edges: list[Edge]) -> list[MergedCluster]:
    """Combine clusters connected by edges; every input name appears once.

    Clusters joined directly or through a chain of edges end up together.

    Each member is labelled with how its exact-match group joined the final
    cluster. The group that holds the final canonical name is the root and is
    labelled exact-normalized. Every other group records the edge on its path
    towards the root (``matched_to`` is the group one step closer), so a
    reviewer can follow the chain from any name back to the canonical one.
    """
    neighbours = _neighbours(edges)
    merged = []
    for component in _connected_components(len(clusters), edges):
        root = _choose_root(clusters, component, neighbours)
        links = _links_towards(root, neighbours)
        members = []
        for idx in component:
            members.extend(_members_of(clusters, idx, links.get(idx)))
        merged.append(MergedCluster(members, clusters[root].canonical_name))
    return merged


def _choose_root(clusters: list[Cluster], component: list[int],
                 neighbours: dict[int, list[tuple[int, Edge]]]) -> int:
    """Pick the exact-match group whose canonical name names the whole cluster.

    First choose_canonical picks the best name over all members. Its
    "fewer letters" rule, though, also favours typos and cut-off names
    ("Cineplex Pctures", "Pruential", "Sandra Day O'Connor College of").
    So if that name's group has fuzzy neighbours with more spellings, the
    largest of them wins instead: a spelling used by more accounts is more
    likely the real one. Neighbours are skipped if they look like regional
    accounts ("RussellStoverUS"), or if they would replace a display name
    with a handle-style name ("Busch Gardens" -> "BuschGardensVA").
    """
    best = choose_canonical([n for idx in component for n in clusters[idx].names])
    first = next(idx for idx in component if best in clusters[idx].names)
    candidates = [first] + [
        other for other, edge in neighbours.get(first, [])
        if edge.match_type == MATCH_FUZZY
        and not any(regional_base(n) for n in clusters[other].names)
        and _display_style(clusters[other].canonical_name) <= _display_style(best)
    ]
    # Most names wins; on a tie, keep the first choice.
    return min(candidates, key=lambda idx: (-len(clusters[idx].names), idx != first))


def _display_style(name: str) -> tuple[bool, bool]:
    """(is a handle, has no spaces); lower looks more like a display name."""
    return is_handle(name), " " not in name


def _connected_components(size: int, edges: list[Edge]) -> list[list[int]]:
    """Group cluster indices 0..size-1 that are linked, directly or transitively."""
    uf = UnionFind(size)
    for edge in edges:
        uf.union(edge.a, edge.b)

    components: dict[int, list[int]] = defaultdict(list)
    for idx in range(size):
        components[uf.find(idx)].append(idx)
    return list(components.values())


def _neighbours(edges: list[Edge]) -> dict[int, list[tuple[int, Edge]]]:
    """Map each cluster index to its (neighbour, edge) pairs, most trusted first.

    Regional links are more reliable than fuzzy ones (see README), so they
    come first; within a type, higher scores come first.
    """
    result: dict[int, list[tuple[int, Edge]]] = defaultdict(list)
    for edge in edges:
        result[edge.a].append((edge.b, edge))
        result[edge.b].append((edge.a, edge))
    for pairs in result.values():
        pairs.sort(key=lambda p: (p[1].match_type != MATCH_REGIONAL, -p[1].score, p[0]))
    return result


def _links_towards(root: int, neighbours: dict[int, list[tuple[int, Edge]]]) -> dict[int, tuple[int, Edge]]:
    """Breadth-first search from root: map each reached index to (parent, edge).

    The parent is the neighbour one step closer to the root, and the edge is
    the link that connects the two. The root itself is not in the result.
    """
    links: dict[int, tuple[int, Edge]] = {}
    visited = {root}
    queue = deque([root])
    while queue:
        current = queue.popleft()
        for other, edge in neighbours.get(current, []):
            if other not in visited:
                visited.add(other)
                links[other] = (current, edge)
                queue.append(other)
    return links


def _members_of(clusters: list[Cluster], idx: int, link: tuple[int, Edge] | None) -> list[Member]:
    """Turn every name in clusters[idx] into a Member, explained by ``link``.

    ``link`` is (parent index, edge), or None for the root group.
    """
    cluster = clusters[idx]
    if link is None:
        match_type, score, matched_to = MATCH_EXACT_NORMALIZED, 100.0, ""
    else:
        parent, edge = link
        match_type, score = edge.match_type, edge.score
        matched_to = clusters[parent].canonical_name
    return [Member(name, cluster.key, match_type, score, matched_to) for name in cluster.names]
