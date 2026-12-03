"""Unit tests for dedup.grouping. Run with: python3 -m unittest discover tests"""

import sys
from pathlib import Path

# Allow running this file directly (python tests/test_x.py) from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest

from dedup.grouping import Cluster, group_exact


def _clusters_by_size(names):
    return sorted((sorted(c.names) for c in group_exact(names)), key=len, reverse=True)


class GroupExactTests(unittest.TestCase):
    def test_variants_grouped_together(self):
        clusters = _clusters_by_size(["@McDonalds", "McDonald's", "McDonald's®", "Wendy's"])
        self.assertEqual(clusters[0], ["@McDonalds", "McDonald's", "McDonald's®"])
        self.assertEqual(clusters[1], ["Wendy's"])

    def test_every_name_in_exactly_one_cluster(self):
        names = ["Nike", "@nike", "Adidas", "🍭", "👑"]
        members = [n for c in group_exact(names) for n in c.names]
        self.assertCountEqual(members, names)

    def test_empty_keys_never_grouped(self):
        # Emoji-only names normalize to "" and must not collapse into one cluster.
        clusters = group_exact(["🍭", "👑"])
        self.assertEqual(len(clusters), 2)

    def test_exact_repeats_removed(self):
        clusters = group_exact(["Nike", "Nike"])
        self.assertEqual(clusters[0].names, ["Nike"])


class CanonicalNameTests(unittest.TestCase):
    def test_prefers_display_name_over_handle(self):
        cluster = Cluster(key="cocacola", names=["@Coca-Cola", "COCA-COLA", "Coca-Cola"])
        self.assertEqual(cluster.canonical_name, "Coca-Cola")

    def test_prefers_name_without_symbols_and_suffix(self):
        cluster = Cluster(key="x", names=["Dial®", "Dial Corporation", "Dial"])
        self.assertEqual(cluster.canonical_name, "Dial")

    def test_prefers_spaced_name_over_camel_case(self):
        cluster = Cluster(key="x", names=["JoMaloneLondon", "Jo Malone London", "@jomalonelondon"])
        self.assertEqual(cluster.canonical_name, "Jo Malone London")

    def test_prefers_apostrophe_spelling(self):
        cluster = Cluster(key="x", names=["McDonalds", "McDonald's", "McDonald's Corporation"])
        self.assertEqual(cluster.canonical_name, "McDonald's")

    def test_prefers_natural_casing(self):
        cluster = Cluster(key="x", names=["7-ELEVEN", "7-ELEVEn", "7-eleven", "7-Eleven"])
        self.assertEqual(cluster.canonical_name, "7-Eleven")


if __name__ == "__main__":
    unittest.main()
