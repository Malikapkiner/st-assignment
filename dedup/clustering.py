"""Merge exact-match clusters into final advertiser clusters using edges.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from dedup.grouping import MATCH_EXACT_NORMALIZED, Cluster, choose_canonical
from dedup.matching import Edge


@dataclass
class Member:
    """One raw name in a final cluster, with how it was attached.

    For names whose exact-match group was linked to other groups,
    ``match_type``/``score``/``matched_to`` describe the strongest such link.
    """

    name: str
    key: str
    match_type: str
    score: float
    matched_to: str


@dataclass
class MergedCluster:
    members: list[Member]

    @property
    def canonical_name(self) -> str:
        return choose_canonical([m.name for m in self.members])


class UnionFind:
    """Minimal disjoint-set with path compression."""

    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # path halving
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        self.parent[self.find(a)] = self.find(b)


def merge_clusters(clusters: list[Cluster], edges: list[Edge]) -> list[MergedCluster]:
    """Combine clusters connected by edges; every input name appears once.

    Clusters joined directly or through a chain of edges end up together.
    Each member records the strongest edge that pulled its cluster in, or an
    exact-normalized match if its cluster was not merged with anything.
    """
    strongest = _strongest_edge_per_cluster(edges)
    merged = []
    for component in _connected_components(len(clusters), edges):
        was_merged = len(component) > 1
        members = []
        for idx in component:
            edge = strongest[idx] if was_merged else None
            members.extend(_members_of(clusters, idx, edge))
        merged.append(MergedCluster(members))
    return merged


def _connected_components(size: int, edges: list[Edge]) -> list[list[int]]:
    """Group cluster indices 0..size-1 that are linked, directly or transitively."""
    uf = UnionFind(size)
    for edge in edges:
        uf.union(edge.a, edge.b)

    components: dict[int, list[int]] = defaultdict(list)
    for idx in range(size):
        components[uf.find(idx)].append(idx)
    return list(components.values())


def _strongest_edge_per_cluster(edges: list[Edge]) -> dict[int, Edge]:
    """Map each cluster index to its highest-scoring edge (earliest wins ties)."""
    strongest: dict[int, Edge] = {}
    for edge in edges:
        for idx in (edge.a, edge.b):
            current = strongest.get(idx)
            if current is None or edge.score > current.score:
                strongest[idx] = edge
    return strongest


def _members_of(clusters: list[Cluster], idx: int, edge: Edge | None) -> list[Member]:
    """Turn every name in clusters[idx] into a Member, explained by ``edge``."""
    cluster = clusters[idx]
    if edge is None:
        match_type, score, matched_to = MATCH_EXACT_NORMALIZED, 100.0, ""
    else:
        other = edge.b if edge.a == idx else edge.a
        match_type, score = edge.match_type, edge.score
        matched_to = clusters[other].canonical_name
    return [Member(name, cluster.key, match_type, score, matched_to) for name in cluster.names]
