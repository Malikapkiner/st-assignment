"""Merge exact-match clusters into final advertiser clusters using edges.

Edges from matching.py are combined with a union-find (disjoint set)
structure: if A~B and B~C, then A, B and C end up in the same cluster.
This transitivity is what lets "Ben & Jerry's Canada" and "Ben & Jerry's
France" meet through "Ben & Jerry's", but it can also chain unrelated names
together through intermediate matches (see README, "Limitations").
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
    """Combine clusters connected by edges; every input name appears once."""
    uf = UnionFind(len(clusters))
    best_edge: dict[int, Edge] = {}
    for edge in edges:
        uf.union(edge.a, edge.b)
        for idx in (edge.a, edge.b):
            if idx not in best_edge or edge.score > best_edge[idx].score:
                best_edge[idx] = edge

    groups: dict[int, list[int]] = defaultdict(list)
    for idx in range(len(clusters)):
        groups[uf.find(idx)].append(idx)

    merged = []
    for indices in groups.values():
        members = []
        for idx in indices:
            cluster = clusters[idx]
            if len(indices) == 1:
                link = (MATCH_EXACT_NORMALIZED, 100.0, "")
            else:
                edge = best_edge[idx]
                other = edge.b if edge.a == idx else edge.a
                link = (edge.match_type, edge.score, clusters[other].canonical_name)
            members.extend(Member(name, cluster.key, *link) for name in cluster.names)
        merged.append(MergedCluster(members))
    return merged
