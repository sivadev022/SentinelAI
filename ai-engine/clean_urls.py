"""Create a validated phishing-only URL dataset from the local PhishTank CSV.

This module only parses URL strings. It never resolves, requests, or otherwise
visits any URL from the dataset.
"""

from __future__ import annotations

import csv
import os
import re
import tempfile
from collections import Counter
from html import unescape
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "datasets"
SOURCE_PATH = DATA_DIR / "phishtank.csv"
OUTPUT_PATH = DATA_DIR / "phishing_urls.csv"
REQUIRED_PHISHTANK_COLUMNS = {"url", "verified", "online"}
OUTPUT_COLUMNS = ("url", "label")


class URLValidationError(ValueError):
    """Raised when a URL is not suitable for an offline URL dataset."""


def extract_markdown_url(value: object) -> str:
    """Return the destination from a Markdown link, or a plain URL unchanged.

    PhishTank's documented CSV is plain CSV, but exports copied through a UI can
    contain values such as ``[visible text](https://example.test/a?x=1&amp;y=2)``.
    HTML entities are decoded before the Markdown wrapper is removed. Parentheses
    that are part of the actual URL are retained; only the outer Markdown wrapper
    is removed.
    """
    if value is None:
        return ""
    # Some exports have been entity-escaped more than once (for example,
    # ``&amp;amp;``). Decode to a fixed point, with a small bound for safety.
    candidate = str(value)
    for _ in range(5):
        decoded = unescape(candidate)
        if decoded == candidate:
            break
        candidate = decoded
    candidate = candidate.strip()

    # Use the final closing parenthesis so parentheses in the URL are not truncated.
    match = re.fullmatch(r"\s*\[[^\]]*\]\((.+)\)\s*", candidate, flags=re.DOTALL)
    if match:
        candidate = match.group(1).strip()
    if len(candidate) >= 2 and candidate.startswith("<") and candidate.endswith(">"):
        candidate = candidate[1:-1].strip()
    return candidate


def _normalise_hostname(hostname: str) -> tuple[str, bool]:
    """Validate and ASCII-normalise a hostname without DNS or other network I/O."""
    try:
        parsed_ip = ip_address(hostname)
    except ValueError:
        try:
            ascii_host = hostname.encode("idna").decode("ascii").lower()
        except UnicodeError as exc:
            raise URLValidationError("hostname cannot be IDNA encoded") from exc
        if not ascii_host or len(ascii_host) > 253:
            raise URLValidationError("hostname has an invalid length")
        labels = ascii_host.rstrip(".").split(".")
        if not labels or any(
            not label
            or len(label) > 63
            or label.startswith("-")
            or label.endswith("-")
            or not re.fullmatch(r"[a-z0-9-]+", label)
            for label in labels
        ):
            raise URLValidationError("hostname has invalid labels")
        return ascii_host, False
    return parsed_ip.compressed.lower(), parsed_ip.version == 6


def normalize_url(value: object) -> str:
    """Extract, validate, and canonicalise an HTTP(S) URL without visiting it.

    Only the scheme and hostname (including IDNA) are normalised. Paths, query
    strings, and fragments are retained because changing them can change meaning.
    """
    candidate = extract_markdown_url(value)
    if not candidate:
        raise URLValidationError("URL is empty")
    if any(character.isspace() or ord(character) < 32 for character in candidate):
        raise URLValidationError("URL contains whitespace or a control character")
    if candidate.startswith("[") or "](" in candidate:
        raise URLValidationError("URL still contains a Markdown wrapper")

    try:
        parsed = urlsplit(candidate)
    except ValueError as exc:
        raise URLValidationError(f"URL cannot be parsed: {exc}") from exc
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise URLValidationError("URL must use http or https")
    if not parsed.netloc or not parsed.hostname:
        raise URLValidationError("URL has no hostname")
    try:
        port = parsed.port  # Detect invalid/non-numeric/out-of-range ports.
    except ValueError as exc:
        raise URLValidationError(f"URL has an invalid port: {exc}") from exc

    hostname, is_ipv6 = _normalise_hostname(parsed.hostname)
    userinfo = ""
    if "@" in parsed.netloc:
        userinfo = parsed.netloc.rsplit("@", 1)[0] + "@"
    host_for_netloc = f"[{hostname}]" if is_ipv6 else hostname
    netloc = userinfo + host_for_netloc
    if port is not None:
        netloc += f":{port}"
    return urlunsplit((scheme, netloc, parsed.path, parsed.query, parsed.fragment))


def validate_labelled_url_csv(path: Path, expected_label: int | None = None) -> int:
    """Assert the exact ``url,label`` CSV contract and return its row count."""
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError("output CSV is empty") from exc
        if tuple(header) != OUTPUT_COLUMNS:
            raise ValueError(f"output header must be {OUTPUT_COLUMNS}, got {header!r}")

        urls: set[str] = set()
        row_count = 0
        for line_number, row in enumerate(reader, start=2):
            if len(row) != 2:
                raise ValueError(f"output row {line_number} does not contain exactly two columns")
            url, label = row
            if label not in {"0", "1"}:
                raise ValueError(f"output row {line_number} has an invalid binary label")
            if expected_label is not None and label != str(expected_label):
                raise ValueError(
                    f"output row {line_number} does not have expected label {expected_label}"
                )
            if not url:
                raise ValueError(f"output row {line_number} has an empty URL")
            if url.startswith("[") or "](" in url:
                raise ValueError(f"output row {line_number} still has a Markdown wrapper")
            if normalize_url(url) != url:
                raise ValueError(f"output row {line_number} is not a normalised URL")
            if url in urls:
                raise ValueError(f"output row {line_number} duplicates an earlier URL")
            urls.add(url)
            row_count += 1
    if not row_count:
        raise ValueError("output contains no URLs")
    return row_count


def validate_output_csv(path: Path) -> int:
    """Validate the phishing-only output, whose label must always be 1."""
    return validate_labelled_url_csv(path, expected_label=1)


def clean_phishtank_urls(
    source_path: Path = SOURCE_PATH, output_path: Path = OUTPUT_PATH
) -> tuple[list[str], Counter[str]]:
    """Filter verified/online records and atomically write ``url,label`` output."""
    source_path = Path(source_path)
    output_path = Path(output_path)
    if not source_path.exists():
        raise FileNotFoundError(f"PhishTank source CSV was not found: {source_path}")

    urls: set[str] = set()
    stats: Counter[str] = Counter()
    with source_path.open("r", newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not REQUIRED_PHISHTANK_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(
                "PhishTank CSV must contain columns: "
                + ", ".join(sorted(REQUIRED_PHISHTANK_COLUMNS))
            )
        for row in reader:
            stats["source_rows"] += 1
            if (row.get("verified") or "").strip().lower() != "yes":
                stats["skipped_not_verified"] += 1
                continue
            if (row.get("online") or "").strip().lower() != "yes":
                stats["skipped_not_online"] += 1
                continue
            try:
                url = normalize_url(row.get("url"))
            except URLValidationError:
                stats["skipped_invalid_url"] += 1
                continue
            if url in urls:
                stats["skipped_duplicate_url"] += 1
                continue
            urls.add(url)
            stats["accepted"] += 1

    sorted_urls = sorted(urls)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.stem}-", suffix=".csv", dir=output_path.parent
    )
    try:
        with os.fdopen(file_descriptor, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(OUTPUT_COLUMNS)
            writer.writerows((url, 1) for url in sorted_urls)
        validated_count = validate_output_csv(Path(temporary_name))
        if validated_count != len(sorted_urls):
            raise ValueError("output validation count does not match cleaned URL count")
        os.replace(temporary_name, output_path)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise
    return sorted_urls, stats


def main() -> None:
    urls, stats = clean_phishtank_urls()
    print(f"Validated phishing records written: {len(urls)}")
    print(f"Source rows: {stats['source_rows']}")
    print(f"Skipped invalid URLs: {stats['skipped_invalid_url']}")
    print(f"Skipped duplicates: {stats['skipped_duplicate_url']}")
    # repr prevents terminals that auto-link text from treating the example as a link.
    print(f"Clean URL example: {urls[0]!r}")
    print("Output checks passed: two columns, non-empty URLs, no Markdown wrappers, no duplicates.")


if __name__ == "__main__":
    main()
