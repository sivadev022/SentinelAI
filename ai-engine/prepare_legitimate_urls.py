"""Prepare an explicitly labelled legitimate-URL dataset for SentinelAI.

This script imports only rows labelled legitimate by UCI's PhiUSIIL dataset; it
does not infer safety from popularity, DNS, or a random domain list. It parses
strings offline and never opens a URL contained in the dataset.
"""

from __future__ import annotations

import argparse
import csv
import os
import tempfile
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path
from typing import TextIO

from clean_urls import (
    OUTPUT_COLUMNS,
    URLValidationError,
    normalize_url,
    validate_labelled_url_csv,
)


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "datasets"
OUTPUT_PATH = DATA_DIR / "legitimate_urls.csv"
# Official UCI archive for dataset id 967; source and label mapping are documented
# in datasets/URL_DATASET_SOURCES.md.
UCI_ARCHIVE_URL = (
    "https://archive.ics.uci.edu/static/public/967/"
    "phiusiil%2Bphishing%2Burl%2Bdataset.zip"
)
UCI_LEGITIMATE_LABEL = "1"


def _field_name(fieldnames: list[str] | None, wanted: str) -> str:
    if not fieldnames:
        raise ValueError("source CSV has no header")
    mapping = {field.strip().lower(): field for field in fieldnames}
    try:
        return mapping[wanted]
    except KeyError as exc:
        raise ValueError(f"source CSV needs a {wanted!r} column") from exc


def prepare_legitimate_urls(source: TextIO, output_path: Path = OUTPUT_PATH) -> tuple[list[str], Counter[str]]:
    """Write unique, validated UCI rows with source label 1 as local label 0."""
    reader = csv.DictReader(source)
    url_column = _field_name(reader.fieldnames, "url")
    label_column = _field_name(reader.fieldnames, "label")
    urls: set[str] = set()
    stats: Counter[str] = Counter()
    for row in reader:
        stats["source_rows"] += 1
        if (row.get(label_column) or "").strip() != UCI_LEGITIMATE_LABEL:
            stats["skipped_non_legitimate_label"] += 1
            continue
        try:
            url = normalize_url(row.get(url_column))
        except URLValidationError:
            stats["skipped_invalid_url"] += 1
            continue
        if url in urls:
            stats["skipped_duplicate_url"] += 1
            continue
        urls.add(url)
        stats["accepted"] += 1

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.stem}-", suffix=".csv", dir=output_path.parent
    )
    sorted_urls = sorted(urls)
    try:
        with os.fdopen(file_descriptor, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(OUTPUT_COLUMNS)
            writer.writerows((url, 0) for url in sorted_urls)
        if validate_labelled_url_csv(Path(temporary_name), expected_label=0) != len(sorted_urls):
            raise ValueError("output validation count does not match extracted URL count")
        os.replace(temporary_name, output_path)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise
    return sorted_urls, stats


def download_and_prepare(output_path: Path = OUTPUT_PATH) -> tuple[list[str], Counter[str]]:
    """Download the official archive to a temporary directory and import it."""
    request = urllib.request.Request(
        UCI_ARCHIVE_URL, headers={"User-Agent": "SentinelAI academic project"}
    )
    with tempfile.TemporaryDirectory(prefix="sentinelai-uci-") as directory:
        archive_path = Path(directory) / "phiusiil.zip"
        with urllib.request.urlopen(request, timeout=120) as response, archive_path.open("wb") as target:
            while chunk := response.read(1024 * 1024):
                target.write(chunk)
        with zipfile.ZipFile(archive_path) as archive:
            csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
            if len(csv_names) != 1:
                raise ValueError("UCI archive did not contain exactly one CSV source file")
            with archive.open(csv_names[0]) as binary_source:
                # utf-8-sig also handles the common BOM in downloaded CSVs.
                import io

                with io.TextIOWrapper(binary_source, encoding="utf-8-sig", newline="") as source:
                    return prepare_legitimate_urls(source, output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download",
        action="store_true",
        help="download the official UCI archive before preparing legitimate_urls.csv",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="an already-downloaded UCI CSV (alternative to --download)",
    )
    args = parser.parse_args()
    if args.download == bool(args.input):
        parser.error("choose exactly one of --download or --input")
    if args.download:
        urls, stats = download_and_prepare()
    else:
        with args.input.open("r", newline="", encoding="utf-8-sig") as source:
            urls, stats = prepare_legitimate_urls(source)
    print(f"Validated legitimate records written: {len(urls)}")
    print(f"Source rows: {stats['source_rows']}")
    print(f"Skipped invalid URLs: {stats['skipped_invalid_url']}")
    print(f"Skipped duplicates: {stats['skipped_duplicate_url']}")
    print(f"Clean URL example: {urls[0]!r}")
    print("Output checks passed: two columns, non-empty URLs, no Markdown wrappers, no duplicates.")


if __name__ == "__main__":
    main()
