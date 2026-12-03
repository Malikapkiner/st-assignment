"""Unit tests for dedup.normalize. Run with: python3 -m unittest discover tests"""

import sys
from pathlib import Path

# Allow running this file directly (python tests/test_x.py) from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest

from dedup.normalize import compact_key, is_handle, normalize, split_camel_case


class CompactKeyTests(unittest.TestCase):
    def test_handle_matches_display_name(self):
        # The example from the problem statement.
        self.assertEqual(compact_key("@benandjerrys"), compact_key("Ben & Jerry's"))

    def test_curly_and_straight_apostrophes_match(self):
        self.assertEqual(compact_key("Ben & Jerry’s"), compact_key("Ben & Jerry's"))

    def test_legal_suffix_removed(self):
        self.assertEqual(compact_key("Penske System, Inc."), "penskesystem")

    def test_trademark_symbol_does_not_become_letters(self):
        self.assertEqual(normalize("FUEL™"), "fuel")


class NormalizeTests(unittest.TestCase):
    def test_accents_stripped(self):
        self.assertEqual(normalize("Ben & Jerry's España"), "ben and jerrys espana")

    def test_camel_case_handle(self):
        self.assertEqual(normalize("@BenJerryNordics"), "ben jerry nordics")

    def test_acronym_followed_by_word(self):
        self.assertEqual(normalize("@3MJapan"), "3m japan")

    def test_underscores_and_dashes(self):
        self.assertEqual(normalize("@-LOTTE-"), "lotte")
        self.assertEqual(normalize("@_loctiteglue"), "loctiteglue")

    def test_leading_the_removed(self):
        self.assertEqual(normalize("The Home Depot"), "home depot")

    def test_never_reduced_to_empty(self):
        self.assertEqual(normalize("The Company"), "company")
        self.assertEqual(normalize("Inc."), "inc")

    def test_non_latin_script_preserved(self):
        self.assertEqual(normalize("PK XD：楽しい"), "pk xd 楽しい")

    def test_escaped_quotes_are_separators(self):
        self.assertEqual(normalize('Babies"R"Us'), "babies r us")


class HelperTests(unittest.TestCase):
    def test_split_camel_case(self):
        self.assertEqual(split_camel_case("20thCenturyStudiosBrasil"),
                         "20th Century Studios Brasil")

    def test_is_handle(self):
        self.assertTrue(is_handle("@1800flowers"))
        self.assertFalse(is_handle("1-800-Flowers"))


if __name__ == "__main__":
    unittest.main()
