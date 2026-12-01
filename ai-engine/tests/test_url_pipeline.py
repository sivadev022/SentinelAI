"""Offline tests for the URL dataset safeguards; no URL is opened or requested."""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path


ENGINE_DIR = Path(__file__).resolve().parents[1]
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from clean_urls import (  # noqa: E402
    URLValidationError,
    clean_phishtank_urls,
    normalize_url,
    validate_output_csv,
)
from train_models import _grouped_splits  # noqa: E402


class URLCleaningTests(unittest.TestCase):
    def test_cleaner_decodes_markdown_and_entities_then_filters_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "phishtank.csv"
            output = root / "phishing_urls.csv"
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow([
                    "phish_id", "url", "phish_detail_url", "submission_time", "verified",
                    "verification_time", "online", "target",
                ])
                writer.writerows([
                    ["1", "[display](https://phish.invalid/a?x=1&amp;y=2)", "", "", "yes", "", "yes", ""],
                    ["2", "https://phish.invalid/a?x=1&y=2", "", "", "yes", "", "yes", ""],
                    ["3", "[display](https://phish.invalid/a_(b))", "", "", "yes", "", "yes", ""],
                    ["4", "mailto:bad@invalid", "", "", "yes", "", "yes", ""],
                    ["5", "https://offline.invalid/", "", "", "yes", "", "no", ""],
                    ["6", "https://unverified.invalid/", "", "", "no", "", "yes", ""],
                ])

            urls, stats = clean_phishtank_urls(source, output)

            self.assertEqual(
                urls,
                ["https://phish.invalid/a?x=1&y=2", "https://phish.invalid/a_(b)"],
            )
            self.assertEqual(stats["skipped_duplicate_url"], 1)
            self.assertEqual(stats["skipped_invalid_url"], 1)
            self.assertEqual(stats["skipped_not_online"], 1)
            self.assertEqual(stats["skipped_not_verified"], 1)
            self.assertEqual(validate_output_csv(output), 2)
            with output.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(list(csv.reader(handle))[0], ["url", "label"])

    def test_normalizer_rejects_markdown_leftovers_and_bad_urls(self):
        self.assertEqual(
            normalize_url("[shown](https://phish.invalid/?q=a&amp;amp;b=c)"),
            "https://phish.invalid/?q=a&b=c",
        )
        for invalid in ("", "ftp://phish.invalid/", "[https://phish.invalid/]", "https://[bad"):
            with self.assertRaises(URLValidationError):
                normalize_url(invalid)


class GroupedSplitTests(unittest.TestCase):
    def test_grouped_folds_do_not_share_hostnames(self):
        labels = [0, 0, 0, 0, 1, 1, 1, 1]
        hosts = ["benign-a", "benign-a", "benign-b", "benign-b", "phish-a", "phish-a", "phish-b", "phish-b"]
        train, test = _grouped_splits(labels, hosts, desired_splits=2, random_state=42)[0]
        self.assertFalse(set(hosts[index] for index in train) & set(hosts[index] for index in test))


if __name__ == "__main__":
    unittest.main()
