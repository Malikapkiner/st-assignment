"""Command-line entry point.

Usage:
    python -m dedup brandnames.csv -o duplicates.csv
    python -m dedup brandnames.csv -o duplicates.csv --exact-only
    python -m dedup brandnames.csv -o duplicates.csv --fuzzy-threshold 95

Reads one advertiser name per line (CSV, first column) and writes every
cluster that contains two or more names, one row per name.

Pipeline:
    1. normalize each name into a compact key          (normalize.py)
    2. group names with identical keys                 (grouping.py)
    3. link groups that are regional variants or fuzzy
       matches of each other                           (matching.py)
    4. merge linked groups with union-find             (clustering.py)
"""

from __future__ import annotations

import argparse
import csv
import sys

from dedup.clustering import MergedCluster, merge_clusters
from dedup.grouping import group_exact
from dedup.matching import DEFAULT_FUZZY_THRESHOLD, fuzzy_edges, regional_edges

OUTPUT_COLUMNS = [
    "cluster_id", "cluster_size", "canonical_name", "name",
    "key", "match_type", "score", "matched_to",
]


def read_names(path: str) -> list[str]:
    """Read the first column of a CSV file, skipping blank rows.

    The csv module is used (rather than reading lines) because some names
    contain commas or escaped quotes, e.g. '"Babies""R""Us"'.
    """
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row[0].strip() for row in csv.reader(f) if row and row[0].strip()]


def write_clusters(clusters: list[MergedCluster], out) -> None:
    """Write duplicate clusters, largest first, one row per member name.

    Within a cluster, rows are ordered by key so that names from the same
    exact-match group stay together.
    """
    duplicates = sorted(
        (c for c in clusters if len(c.members) > 1),
        key=lambda c: (-len(c.members), c.canonical_name),
    )
    writer = csv.writer(out)
    writer.writerow(OUTPUT_COLUMNS)
    for cluster_id, cluster in enumerate(duplicates, start=1):
        canonical = cluster.canonical_name
        for m in sorted(cluster.members, key=lambda m: (m.key, m.name)):
            writer.writerow([cluster_id, len(cluster.members), canonical, m.name,
                             m.key, m.match_type, round(m.score, 1), m.matched_to])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Find potential duplicate advertiser names.")
    parser.add_argument("input", help="CSV file with one advertiser name per row")
    parser.add_argument("-o", "--output", help="output CSV path (default: stdout)")
    parser.add_argument("--exact-only", action="store_true",
                        help="only group names with identical normalized keys")
    parser.add_argument("--fuzzy-threshold", type=float, default=DEFAULT_FUZZY_THRESHOLD,
                        help=f"minimum fuzz.ratio for fuzzy links (default {DEFAULT_FUZZY_THRESHOLD})")
    args = parser.parse_args(argv)

    names = read_names(args.input)
    exact = group_exact(names)
    edges = [] if args.exact_only else (
        regional_edges(exact) + fuzzy_edges(exact, args.fuzzy_threshold)
    )
    clusters = merge_clusters(exact, edges)

    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            write_clusters(clusters, f)
    else:
        write_clusters(clusters, sys.stdout)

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
