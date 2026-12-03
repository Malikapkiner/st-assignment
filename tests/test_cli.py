"""Tests for the command-line entry point: CSV reading, CSV writing and main().

Run with: python -m unittest discover tests  (requires rapidfuzz)
"""

import sys
from pathlib import Path

# Allow running this file directly (python tests/test_x.py) from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from dedup.__main__ import LINK_COLUMNS, OUTPUT_COLUMNS, main, read_names, write_clusters
from dedup.clustering import merge_clusters
from dedup.grouping import group_exact


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_input(self, text: str, encoding: str = "utf-8") -> str:
        path = self.tmp / "names.csv"
        path.write_text(text, encoding=encoding)
        return str(path)


class ReadNamesTests(TempDirTestCase):
    def test_reads_first_column_one_name_per_row(self):
        path = self.write_input("Nike\n@nike\nAdidas\n")
        self.assertEqual(read_names(path), ["Nike", "@nike", "Adidas"])

    def test_quoted_name_with_comma(self):
        path = self.write_input('"Penske System, Inc."\nNike\n')
        self.assertEqual(read_names(path), ["Penske System, Inc.", "Nike"])

    def test_escaped_quotes(self):
        # The real input contains '"Babies""R""Us"'.
        path = self.write_input('"Babies""R""Us"\n')
        self.assertEqual(read_names(path), ['Babies"R"Us'])

    def test_only_first_column_is_used(self):
        path = self.write_input("Nike,extra,columns\n")
        self.assertEqual(read_names(path), ["Nike"])

    def test_blank_and_whitespace_rows_skipped(self):
        path = self.write_input("Nike\n\n   \n  Adidas  \n")
        self.assertEqual(read_names(path), ["Nike", "Adidas"])

    def test_utf8_bom_is_removed(self):
        # Excel writes a BOM; it must not become part of the first name.
        path = self.write_input("Nike\nAdidas\n", encoding="utf-8-sig")
        self.assertEqual(read_names(path)[0], "Nike")

    def test_windows_line_endings(self):
        path = self.tmp / "names.csv"
        path.write_bytes(b"Nike\r\nAdidas\r\n")
        self.assertEqual(read_names(str(path)), ["Nike", "Adidas"])

    def test_unicode_names_preserved(self):
        path = self.write_input("L'Oréal Paris\nMcDonald’s 🇨🇦\nسنتربوينت\n")
        self.assertEqual(read_names(path), ["L'Oréal Paris", "McDonald’s 🇨🇦", "سنتربوينت"])


class WriteClustersTests(unittest.TestCase):
    def _rows(self, names):
        exact = group_exact(names)
        out = io.StringIO()
        write_clusters(merge_clusters(exact, []), out)
        out.seek(0)
        return list(csv.DictReader(out))

    def test_header(self):
        out = io.StringIO()
        write_clusters([], out)
        self.assertEqual(out.getvalue().strip(), ",".join(OUTPUT_COLUMNS))

    def test_singletons_not_written(self):
        rows = self._rows(["Nike", "@nike", "Adidas"])
        self.assertEqual(sorted(r["name"] for r in rows), ["@nike", "Nike"])

    def test_largest_cluster_first_with_sequential_ids(self):
        rows = self._rows(["Nike", "@nike", "McDonald's", "@McDonalds", "McDonalds"])
        self.assertEqual([r["cluster_id"] for r in rows], ["1", "1", "1", "2", "2"])
        self.assertEqual([r["cluster_size"] for r in rows], ["3", "3", "3", "2", "2"])
        self.assertEqual(rows[0]["canonical_name"], "McDonald's")
        self.assertEqual(rows[3]["canonical_name"], "Nike")

    def test_names_with_commas_and_quotes_round_trip(self):
        names = ["Penske System, Inc.", "Penske System", 'Babies"R"Us', "Babies R Us"]
        rows = self._rows(names)
        self.assertCountEqual([r["name"] for r in rows], names)


class MainTests(TempDirTestCase):
    NAMES = "\n".join([
        "Ben & Jerry's", "@benandjerrys", "Ben & Jerry's Canada",
        "Cineplex Pictures", "Cineplex Pctures",
        "Nike",
        '"Penske System, Inc."', "Penske System",
    ]) + "\n"

    def run_main(self, *args):
        """Run main() and return (rows by name, stderr text)."""
        input_path = self.write_input(self.NAMES)
        output_path = self.tmp / "out.csv"
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            main([input_path, "-o", str(output_path), *args])
        with open(output_path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        return {r["name"]: r for r in rows}, stderr.getvalue()

    def test_default_run(self):
        rows, stderr = self.run_main()
        self.assertEqual(rows["Ben & Jerry's Canada"]["match_type"], "regional_variant")
        self.assertEqual(rows["Cineplex Pctures"]["cluster_id"], rows["Cineplex Pictures"]["cluster_id"])
        self.assertIn("Penske System, Inc.", rows)
        self.assertNotIn("Nike", rows)  # singleton
        self.assertIn("8 names -> 4 advertisers", stderr)

    def test_exact_only(self):
        rows, stderr = self.run_main("--exact-only")
        self.assertNotIn("Ben & Jerry's Canada", rows)
        self.assertNotIn("Cineplex Pctures", rows)
        self.assertEqual({r["match_type"] for r in rows.values()}, {"exact_normalized"})
        self.assertIn("(0 regional/fuzzy links)", stderr)

    def test_fuzzy_threshold_option(self):
        # "cineplexpictures" vs "cineplexpctures" scores ~96.8.
        rows, _ = self.run_main("--fuzzy-threshold", "99")
        self.assertNotIn("Cineplex Pctures", rows)
        rows, _ = self.run_main("--fuzzy-threshold", "95")
        self.assertIn("Cineplex Pctures", rows)

    def test_links_file_lists_every_link(self):
        links_path = self.tmp / "links.csv"
        rows, _ = self.run_main("--links", str(links_path))
        with open(links_path, encoding="utf-8", newline="") as f:
            links = list(csv.DictReader(f))
        self.assertEqual(list(links[0].keys()), LINK_COLUMNS)
        pairs = {(l["match_type"], frozenset((l["key_a"], l["key_b"]))) for l in links}
        self.assertEqual(pairs, {
            ("regional_variant", frozenset(("benandjerrys", "benandjerryscanada"))),
            ("fuzzy", frozenset(("cineplexpictures", "cineplexpctures"))),
        })
        for link in links:
            self.assertEqual(link["cluster_id"], rows[link["name_a"]]["cluster_id"])

    def test_rejected_link_splits_cluster(self):
        links_path = self.tmp / "links.csv"
        self.run_main("--links", str(links_path))
        with open(links_path, encoding="utf-8", newline="") as f:
            fuzzy = [l for l in csv.DictReader(f) if l["match_type"] == "fuzzy"]
        reject_path = self.tmp / "rejected.csv"
        with open(reject_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=LINK_COLUMNS)
            writer.writeheader()
            writer.writerows(fuzzy)

        rows, stderr = self.run_main("--reject", str(reject_path))
        self.assertNotIn("Cineplex Pctures", rows)       # now a singleton
        self.assertIn("Ben & Jerry's Canada", rows)      # other links kept
        self.assertIn("(1 regional/fuzzy links)", stderr)

    def test_writes_to_stdout_without_output_option(self):
        input_path = self.write_input(self.NAMES)
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            main([input_path])
        lines = stdout.getvalue().splitlines()
        self.assertEqual(lines[0], ",".join(OUTPUT_COLUMNS))
        self.assertTrue(any("@benandjerrys" in line for line in lines))
        self.assertNotIn("names ->", stdout.getvalue())  # summary goes to stderr only

    def test_missing_input_argument_exits(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main([])


if __name__ == "__main__":
    unittest.main()
