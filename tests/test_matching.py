"""Tests for regional/fuzzy matching and cluster merging.

Run with: python -m unittest discover tests  (requires rapidfuzz)
"""

import sys
from pathlib import Path

# Allow running this file directly (python tests/test_x.py) from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest

from dedup.clustering import merge_clusters
from dedup.grouping import group_exact
from dedup.matching import MATCH_FUZZY, MATCH_REGIONAL, fuzzy_edges, regional_edges
from dedup.normalize import regional_base


def _final_groups(names):
    exact = group_exact(names)
    merged = merge_clusters(exact, regional_edges(exact) + fuzzy_edges(exact))
    return sorted(sorted(m.name for m in c.members) for c in merged)


class RegionalBaseTests(unittest.TestCase):
    def test_trailing_region_token(self):
        self.assertEqual(regional_base("Ben & Jerry's Canada"), "benandjerrys")
        self.assertEqual(regional_base("Tempur-Pedic CDN"), "tempurpedic")

    def test_camel_case_handle(self):
        self.assertEqual(regional_base("@20thCenturyStudiosBrasil"), "20thcenturystudios")

    def test_region_glued_to_lowercase_handle(self):
        self.assertEqual(regional_base("lorealparisfrance"), "lorealparis")

    def test_short_code_not_stripped_inside_word(self):
        # "campus" ends in "us" but has no separate region token.
        self.assertIsNone(regional_base("Campus"))

    def test_region_alone_is_not_a_base(self):
        self.assertIsNone(regional_base("Canada"))
        self.assertIsNone(regional_base("Pet UK"))  # base "pet" is too short

    def test_word_like_code_in_plain_text_is_not_a_region(self):
        # "us", "in", "me", "it" ... are also English words.
        self.assertIsNone(regional_base("Visit Us"))
        self.assertIsNone(regional_base("Contact Us"))
        self.assertIsNone(regional_base("Sign In"))
        self.assertIsNone(regional_base("@LinkedIn"))
        self.assertIsNone(regional_base("BetterMe"))

    def test_word_like_code_in_capitals_or_after_punctuation_is_a_region(self):
        self.assertEqual(regional_base("@PrimeVideoIT"), "primevideo")
        self.assertEqual(regional_base("HelloFresh BE"), "hellofresh")
        self.assertEqual(regional_base("dyson_my"), "dyson")
        self.assertEqual(regional_base("amazon.it"), "amazon")

    def test_co_before_country_code_is_stripped(self):
        # "co" is also a legal suffix, but in a domain it precedes the country.
        self.assertEqual(regional_base("Amazon.co.uk"), "amazon")


class MatchingTests(unittest.TestCase):
    def test_regional_variants_join_base_brand(self):
        groups = _final_groups(["Ben & Jerry's", "Ben & Jerry's Canada", "@benandjerrys", "Nike"])
        self.assertIn(["@benandjerrys", "Ben & Jerry's", "Ben & Jerry's Canada"], groups)

    def test_regional_siblings_join_without_base(self):
        groups = _final_groups(["Disney Store UK", "Disney Store FR"])
        self.assertEqual(groups, [["Disney Store FR", "Disney Store UK"]])

    def test_fuzzy_typo_joins(self):
        exact = group_exact(["Cineplex Pictures", "Cineplex Pctures"])
        self.assertEqual([e.match_type for e in fuzzy_edges(exact)], [MATCH_FUZZY])

    def test_different_numbers_not_fuzzy_matched(self):
        exact = group_exact(["Livraison gratuite dès 59", "Livraison gratuite dès 90"])
        self.assertEqual(fuzzy_edges(exact), [])

    def test_short_keys_not_fuzzy_matched(self):
        exact = group_exact(["CIT Bank", "Citibank"])
        self.assertEqual(fuzzy_edges(exact), [])

    def test_regional_edge_type(self):
        exact = group_exact(["Gerber", "Gerber Canada"])
        self.assertEqual([e.match_type for e in regional_edges(exact)], [MATCH_REGIONAL])


class MergeTests(unittest.TestCase):
    def test_every_name_kept_once(self):
        names = ["Gerber", "Gerber Canada", "Nike", "@nike", "🍭"]
        exact = group_exact(names)
        merged = merge_clusters(exact, regional_edges(exact))
        self.assertCountEqual([m.name for c in merged for m in c.members], names)

    def test_canonical_is_base_brand(self):
        exact = group_exact(["Gerber Canada", "Gerber", "Gerber France"])
        merged = merge_clusters(exact, regional_edges(exact))
        self.assertEqual(merged[0].canonical_name, "Gerber")


if __name__ == "__main__":
    unittest.main()
