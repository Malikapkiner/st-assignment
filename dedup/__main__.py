"""Command-line entry point.

Usage:
    python -m dedup brandnames.csv -o duplicates.csv
    python -m dedup brandnames.csv -o duplicates.csv --exact-only
    python -m dedup brandnames.csv -o duplicates.csv --fuzzy-threshold 95
    python -m dedup brandnames.csv -o duplicates.csv --links links.csv
    python -m dedup brandnames.csv -o duplicates.csv --reject rejected.csv

Reads one advertiser name per line (CSV, first column) and writes every
cluster that contains two or more names, one row per name.

--links writes every regional/fuzzy link as its own row, for review. Rows
copied from that file into a --reject file are dropped before merging, so a
rejected link no longer joins its two groups.

Pipeline:
    1. normalize each name into a compact key          (normalize.py)
    2. group names with identical keys                 (grouping.py)
    3. link groups that are regional variants or fuzzy
       matches of each other                           (matching.py)
    4. drop links rejected by a reviewer (--reject)
    5. merge linked groups with union-find             (clustering.py)
"""

from __future__ import annotations

import argparse
import csv
import sys

from dedup.clustering import MergedCluster, merge_clusters
from dedup.grouping import Cluster, group_exact
from dedup.matching import DEFAULT_FUZZY_THRESHOLD, MATCH_FUZZY, Edge, fuzzy_edges, regional_edges

OUTPUT_COLUMNS = [
    "cluster_id", "cluster_size", "canonical_name", "name",
    "key", "match_type", "score", "matched_to",
]
LINK_COLUMNS = ["cluster_id", "match_type", "score", "name_a", "key_a", "name_b", "key_b"]


def read_names(path: str) -> list[str]:
    """Read the first column of a CSV file, skipping blank rows.

    The csv module is used (rather than reading lines) because some names
    contain commas or escaped quotes, e.g. '"Babies""R""Us"'.
    """
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row[0].strip() for row in csv.reader(f) if row and row[0].strip()]


def read_rejected(path: str) -> set[frozenset[str]]:
    """Read rejected links as unordered key pairs.

    The file is a CSV with key_a and key_b columns, e.g. rows copied from the
    --links output. Other columns are ignored.
    """
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {frozenset((row["key_a"], row["key_b"])) for row in csv.DictReader(f)}


def drop_rejected(clusters: list[Cluster], edges: list[Edge],
                  rejected: set[frozenset[str]]) -> list[Edge]:
    """Remove edges whose two group keys form a rejected pair."""
    return [e for e in edges
            if frozenset((clusters[e.a].key, clusters[e.b].key)) not in rejected]


def duplicate_clusters(clusters: list[MergedCluster]) -> list[MergedCluster]:
    """Clusters with two or more names, largest first; position + 1 is the cluster_id."""
    return sorted(
        (c for c in clusters if len(c.members) > 1),
        key=lambda c: (-len(c.members), c.canonical_name),
    )


def write_clusters(clusters: list[MergedCluster], out) -> None:
    """Write duplicate clusters, largest first, one row per member name.

    Within a cluster, rows are ordered by key so that names from the same
    exact-match group stay together.
    """
    writer = csv.writer(out)
    writer.writerow(OUTPUT_COLUMNS)
    for cluster_id, cluster in enumerate(duplicate_clusters(clusters), start=1):
        canonical = cluster.canonical_name
        for m in sorted(cluster.members, key=lambda m: (m.key, m.name)):
            writer.writerow([cluster_id, len(cluster.members), canonical, m.name,
                             m.key, m.match_type, round(m.score, 1), m.matched_to])


def write_links(exact: list[Cluster], edges: list[Edge],
                merged: list[MergedCluster], out) -> None:
    """Write one row per link between two exact-match groups.

    Unlike the cluster file, which labels each name with a single link, this
    lists every link, so each one can be accepted or rejected on its own.
    Rows are grouped by cluster_id; within a cluster, fuzzy links come first
    (they need review most), lowest score first.
    """
    cluster_id = {m.key: i for i, c in enumerate(duplicate_clusters(merged), start=1)
                  for m in c.members}
    rows = []
    for e in edges:
        a, b = exact[e.a], exact[e.b]
        rows.append([cluster_id[a.key], e.match_type, round(e.score, 1),
                     a.canonical_name, a.key, b.canonical_name, b.key])
    rows.sort(key=lambda r: (r[0], r[1] != MATCH_FUZZY, r[2], r[4], r[6]))
    writer = csv.writer(out)
    writer.writerow(LINK_COLUMNS)
    writer.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Find potential duplicate advertiser names.")
    parser.add_argument("input", help="CSV file with one advertiser name per row")
    parser.add_argument("-o", "--output", help="output CSV path (default: stdout)")
    parser.add_argument("--exact-only", action="store_true",
                        help="only group names with identical normalized keys")
    parser.add_argument("--fuzzy-threshold", type=float, default=DEFAULT_FUZZY_THRESHOLD,
                        help=f"minimum fuzz.ratio for fuzzy links (default {DEFAULT_FUZZY_THRESHOLD})")
    parser.add_argument("--links", metavar="PATH",
                        help="also write every regional/fuzzy link, one row per link")
    parser.add_argument("--reject", metavar="PATH",
                        help="CSV of links to ignore (key_a, key_b columns, e.g. rows from --links)")
    args = parser.parse_args(argv)

    names = read_names(args.input)
    exact = group_exact(names)
    edges = [] if args.exact_only else (
        regional_edges(exact) + fuzzy_edges(exact, args.fuzzy_threshold)
    )
    if args.reject:
        edges = drop_rejected(exact, edges, read_rejected(args.reject))
    clusters = merge_clusters(exact, edges)

    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            write_clusters(clusters, f)
    else:
        write_clusters(clusters, sys.stdout)
    if args.links:
        with open(args.links, "w", encoding="utf-8", newline="") as f:
            write_links(exact, edges, clusters, f)

    dup_clusters = [c for c in clusters if len(c.members) > 1]
    print(
        f"{len(names)} names -> {len(clusters)} advertisers; "
        f"{len(dup_clusters)} duplicate clusters covering "
        f"{sum(len(c.members) for c in dup_clusters)} names "
        f"({len(edges)} regional/fuzzy links)",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
