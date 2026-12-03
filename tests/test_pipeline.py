"""End-to-end checks of the per-name labels (match_type / score / matched_to).

The cluster contents can be right while the explanation is wrong. These tests
pin down what each label must mean:

* the group holding the canonical name is "exact_normalized" with no
  matched_to (it did not join anything; the others joined it);
* every other group's matched_to points one step closer to that group, so
  following matched_to from any name ends at the canonical name;
* a regional link is reported in preference to a fuzzy one.

Run with: python -m unittest discover tests  (requires rapidfuzz)
"""

import sys
from pathlib import Path

# Allow running this file directly (python tests/test_x.py) from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest

from dedup.clustering import merge_clusters
from dedup.grouping import MATCH_EXACT_NORMALIZED, group_exact
from dedup.matching import MATCH_FUZZY, MATCH_REGIONAL, Edge, fuzzy_edges, regional_edges


def _run(names):
    """Full pipeline; returns the merged clusters."""
    exact = group_exact(names)
    return merge_clusters(exact, regional_edges(exact) + fuzzy_edges(exact))


def _members_by_name(names):
    return {m.name: m for c in _run(names) for m in c.members}


class CanonicalGroupLabelTests(unittest.TestCase):
    def test_base_brand_is_not_labelled_regional_variant(self):
        # Regression: "gerber" ~ "gerberca" scores higher than
        # "gerber" ~ "gerbercanada", and the old code labelled "Gerber"
        # itself as a regional variant of "gerber_ca".
        members = _members_by_name(["Gerber", "gerber", "gerber_ca", "Gerber Canada"])
        for name in ("Gerber", "gerber"):
            self.assertEqual(members[name].match_type, MATCH_EXACT_NORMALIZED, name)
            self.assertEqual(members[name].matched_to, "", name)
            self.assertEqual(members[name].score, 100.0, name)
        for name in ("gerber_ca", "Gerber Canada"):
            self.assertEqual(members[name].match_type, MATCH_REGIONAL, name)
            self.assertEqual(members[name].matched_to, "Gerber", name)

    def test_regional_accounts_point_at_base_brand(self):
        members = _members_by_name([
            "Ben & Jerry's", "@benandjerrys", "Ben & Jerry's UK", "Ben & Jerry's Canada",
        ])
        self.assertEqual(members["@benandjerrys"].match_type, MATCH_EXACT_NORMALIZED)
        self.assertEqual(members["Ben & Jerry's"].match_type, MATCH_EXACT_NORMALIZED)
        self.assertEqual(members["Ben & Jerry's UK"].matched_to, "Ben & Jerry's")
        self.assertEqual(members["Ben & Jerry's Canada"].matched_to, "Ben & Jerry's")

    def test_fuzzy_typo_points_at_canonical(self):
        members = _members_by_name(["Cineplex Pictures", "cineplexpictures", "Cineplex Pctures"])
        self.assertEqual(members["Cineplex Pictures"].match_type, MATCH_EXACT_NORMALIZED)
        self.assertEqual(members["Cineplex Pctures"].match_type, MATCH_FUZZY)
        self.assertEqual(members["Cineplex Pctures"].matched_to, "Cineplex Pictures")

    def test_unmerged_group_is_exact(self):
        members = _members_by_name(["Nike", "@nike"])
        self.assertEqual({m.match_type for m in members.values()}, {MATCH_EXACT_NORMALIZED})


class MergedCanonicalNameTests(unittest.TestCase):
    """Which name represents a merged cluster (clustering._choose_root)."""

    def _canonical(self, names):
        [cluster] = [c for c in _run(names) if len(c.members) > 1]
        return cluster.canonical_name

    def test_typo_does_not_win_over_more_common_spelling(self):
        # "Fewer letters" alone would pick the typo "Cineplex Pctures".
        names = ["Cineplex Pictures", "cineplexpictures", "Cineplex Pctures"]
        self.assertEqual(self._canonical(names), "Cineplex Pictures")

    def test_cut_off_name_does_not_win(self):
        names = ["Best Western Hotels & Resorts", "Best Western Hotels and Resorts",
                 "Best Western Hotels & Res"]
        self.assertEqual(self._canonical(names), "Best Western Hotels & Resorts")

    def test_single_spellings_keep_heuristic_choice(self):
        # No group is larger, so the usual heuristic decides.
        self.assertEqual(self._canonical(["TELUS Business", "TELUS Busines"]), "TELUS Busines")

    def test_larger_regional_group_does_not_take_over(self):
        # The Canadian account has more spellings, but it is regional, not a typo.
        names = ["Gerber", "Gerber Canada", "GERBER Canada", "@gerbercanada"]
        self.assertEqual(self._canonical(names), "Gerber")

    def test_larger_regional_fuzzy_neighbour_does_not_take_over(self):
        # "russellstover" ~ "russellstoverus" is a fuzzy link (score ~93), but
        # the larger group is a US account and must not name the brand.
        names = ["Russell Stover", "RussellStoverUS", "Russell Stover US"]
        self.assertEqual(self._canonical(names), "Russell Stover")

    def test_handle_style_name_does_not_replace_display_name(self):
        names = ["Stick Grip", "stick_grips", "@stickgrips"]
        self.assertEqual(self._canonical(names), "Stick Grip")


class LabelInvariantTests(unittest.TestCase):
    NAMES = [
        "Gerber", "gerber_ca", "Gerber Canada", "gerber_es", "Gerber México", "GerberMexico",
        "Ben & Jerry's", "@benandjerrys", "Ben & Jerry's UK", "Ben & Jerry's Canada",
        "Ben & Jerry's France", "Disney Store UK", "Disney Store FR",
        "Cineplex Pictures", "Cineplex Pctures", "Red Baron Pizza", "@redbaronpizzas",
        "L'Oréal Paris", "lorealparisfrance", "L'Oreal Paris Canada",
        "Nike", "@nike", "🍭",
    ]

    def test_exactly_one_root_group_per_cluster(self):
        for cluster in _run(self.NAMES):
            roots = {m.key for m in cluster.members if m.matched_to == ""}
            self.assertEqual(len(roots), 1, [m.name for m in cluster.members])

    def test_root_group_holds_canonical_name(self):
        for cluster in _run(self.NAMES):
            canonical = next(m for m in cluster.members if m.name == cluster.canonical_name)
            self.assertEqual(canonical.match_type, MATCH_EXACT_NORMALIZED)
            self.assertEqual(canonical.matched_to, "")

    def test_matched_to_chain_ends_at_canonical_name(self):
        for cluster in _run(self.NAMES):
            # matched_to holds a group's canonical name; map it back to that group.
            group_of = {m.name: m for m in cluster.members}
            for member in cluster.members:
                seen = set()
                current = member
                while current.matched_to:
                    self.assertNotIn(current.key, seen, "matched_to forms a cycle")
                    seen.add(current.key)
                    self.assertIn(current.matched_to, group_of,
                                  "matched_to must name a member of the same cluster")
                    current = group_of[current.matched_to]
                self.assertEqual(current.key, group_of[cluster.canonical_name].key, member.name)

    def test_non_root_labels_are_links(self):
        for cluster in _run(self.NAMES):
            for m in cluster.members:
                if m.matched_to:
                    self.assertIn(m.match_type, (MATCH_REGIONAL, MATCH_FUZZY), m.name)


class LinkPreferenceTests(unittest.TestCase):
    def test_regional_link_reported_over_higher_scoring_fuzzy_link(self):
        # Two groups connected by both kinds of edge: the more trusted
        # regional label must win even though the fuzzy score is higher.
        exact = group_exact(["Acme Widgets", "Acme Widgets Canada"])
        root = next(i for i, c in enumerate(exact) if c.key == "acmewidgets")
        other = 1 - root
        edges = [Edge(root, other, MATCH_FUZZY, 99.0), Edge(root, other, MATCH_REGIONAL, 70.0)]
        members = {m.name: m for c in merge_clusters(exact, edges) for m in c.members}
        self.assertEqual(members["Acme Widgets Canada"].match_type, MATCH_REGIONAL)
        self.assertEqual(members["Acme Widgets Canada"].score, 70.0)

    def test_chain_labels_follow_path(self):
        # A ~ B (regional) and B ~ C (fuzzy): C's label points at B, not A.
        exact = group_exact(["Alpha Brand", "Alpha Brand Canada", "Alpha Brand Canadaa"])
        idx = {c.key: i for i, c in enumerate(exact)}
        a, b, c = idx["alphabrand"], idx["alphabrandcanada"], idx["alphabrandcanadaa"]
        edges = [Edge(a, b, MATCH_REGIONAL, 80.0), Edge(b, c, MATCH_FUZZY, 97.0)]
        members = {m.name: m for cl in merge_clusters(exact, edges) for m in cl.members}
        self.assertEqual(members["Alpha Brand"].match_type, MATCH_EXACT_NORMALIZED)
        self.assertEqual(members["Alpha Brand Canada"].matched_to, "Alpha Brand")
        self.assertEqual(members["Alpha Brand Canadaa"].match_type, MATCH_FUZZY)
        self.assertEqual(members["Alpha Brand Canadaa"].matched_to, "Alpha Brand Canada")


if __name__ == "__main__":
    unittest.main()
