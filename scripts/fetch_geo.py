#!/usr/bin/env python3
"""Fail-fast NCBI GEO downloader for research-synthesis bioinfo mode.

Downloads real GEO series matrix and/or supplementary files via NCBI HTTPS FTP
mirror. Enforces strict Fail-Fast: any network timeout, non-200 HTTP status,
missing target directory, or zero-byte file exits immediately with code 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

GSE_RE = re.compile(r"^GSE(\d+)$", re.IGNORECASE)
GEO_BASE = "https://ftp.ncbi.nlm.nih.gov/geo/series"
USER_AGENT = "research-synthesis-fetch-geo/1.0 (Python urllib)"


class _HrefParser(HTMLParser):
    """Extract file links from Apache/NCBI directory index HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for k, v in attrs:
            if k.lower() == "href" and v:
                # Directory indexes also contain navigation and external policy links.
                if v in (".", "..") or any(c in v for c in "/\\:?#"):
                    continue
                self.links.append(v)


def normalize_gse(raw: str) -> tuple[str, str]:
    """Return (GSE_ID, GEO_prefix) e.g. ('GSE123456', 'GSE123nnn')."""
    m = GSE_RE.match(raw.strip())
    if not m:
        raise ValueError(f"Invalid GSE accession: {raw!r} (expected format like GSE123456)")
    num = int(m.group(1))
    gse = f"GSE{num}"
    prefix = "GSEnnn" if num < 1000 else f"GSE{num // 1000}nnn"
    return gse, prefix


def list_remote_dir(url: str, timeout: int) -> tuple[int, list[str]]:
    """List files in a remote NCBI GEO directory. Returns (http_status, filenames)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            if status != 200:
                return status, []
            html = resp.read().decode("utf-8", errors="replace")
            parser = _HrefParser()
            parser.feed(html)
            return 200, parser.links
    except urllib.error.HTTPError as exc:
        return exc.code, []
    except Exception as exc:
        print(f"[FAIL-FAST] Network error listing {url}: {exc}", file=sys.stderr)
        sys.exit(1)


def download_file(url: str, dest: Path, timeout: int, overwrite: bool = False) -> dict:
    """Download a single file atomically with strict HTTP 200 and non-zero size check."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not overwrite:
        size = dest.stat().st_size
        if size > 0:
            print(f"[SKIP] Already exists ({size:,} bytes): {dest}")
            return {
                "filename": dest.name,
                "url": url,
                "path": f"{dest.parent.name}/{dest.name}",
                "size_bytes": size,
                "status": "skipped_existing",
            }
        print(f"[WARN] Existing file is 0 bytes, re-downloading: {dest}", file=sys.stderr)

    part = dest.with_suffix(dest.suffix + ".part")
    if part.exists():
        part.unlink()

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    sha256 = hashlib.sha256()
    total_bytes = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            if status != 200:
                print(f"[FAIL-FAST] HTTP {status} downloading {url}", file=sys.stderr)
                sys.exit(1)
            with part.open("wb") as fh:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    fh.write(chunk)
                    sha256.update(chunk)
                    total_bytes += len(chunk)
    except Exception as exc:
        if part.exists():
            part.unlink()
        print(f"[FAIL-FAST] Download failed for {url}: {exc}", file=sys.stderr)
        sys.exit(1)

    if total_bytes <= 0:
        if part.exists():
            part.unlink()
        print(f"[FAIL-FAST] Downloaded file is 0 bytes: {url}", file=sys.stderr)
        sys.exit(1)

    part.replace(dest)
    digest = sha256.hexdigest()
    print(f"[OK] Downloaded {dest.name} ({total_bytes:,} bytes, sha256={digest[:12]}...)")
    return {
        "filename": dest.name,
        "url": url,
        "path": f"{dest.parent.name}/{dest.name}",
        "size_bytes": total_bytes,
        "sha256": digest,
        "status": "downloaded",
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fail-fast downloader for NCBI GEO series matrix and supplementary files."
    )
    parser.add_argument("--gse", required=True, help="GEO Series accession, e.g. GSE123456")
    parser.add_argument("--outdir", required=True, help="Output directory, e.g. 08_bioinfo/raw_data")
    parser.add_argument(
        "--kind",
        choices=("both", "matrix", "suppl"),
        default="both",
        help="Which GEO folders to fetch (default: both)",
    )
    parser.add_argument(
        "--pattern",
        default=None,
        help="Optional regex to filter filenames (case-insensitive)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List remote files without downloading",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="HTTP timeout in seconds (default: 120)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing non-empty files",
    )
    args = parser.parse_args()

    try:
        gse, prefix = normalize_gse(args.gse)
    except ValueError as exc:
        print(f"[FAIL-FAST] {exc}", file=sys.stderr)
        sys.exit(1)

    pat = re.compile(args.pattern, re.IGNORECASE) if args.pattern else None
    kinds = ["matrix", "suppl"] if args.kind == "both" else [args.kind]
    targets: list[tuple[str, str, str]] = []  # (kind, filename, url)

    for k in kinds:
        dir_url = f"{GEO_BASE}/{prefix}/{gse}/{k}/"
        status, files = list_remote_dir(dir_url, timeout=args.timeout)
        if status != 200:
            if args.kind != "both" or status != 404:
                print(
                    f"[FAIL-FAST] Remote GEO directory {dir_url} returned HTTP {status}.",
                    file=sys.stderr,
                )
                sys.exit(1)
            print(f"[INFO] Optional directory not present (HTTP {status}): {dir_url}")
            continue
        for fname in files:
            if pat and not pat.search(fname):
                continue
            targets.append((k, fname, dir_url + fname))

    if not targets:
        print(
            f"[FAIL-FAST] No downloadable files found for {gse} (kind={args.kind}, pattern={args.pattern}).",
            file=sys.stderr,
        )
        sys.exit(1)

    if args.list:
        print(f"Found {len(targets)} file(s) for {gse}:")
        for k, fname, url in targets:
            print(f"  [{k}] {fname} -> {url}")
        return

    gse_dir = Path(args.outdir) / gse
    gse_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict] = []
    for k, fname, url in targets:
        dest = gse_dir / k / fname
        rec = download_file(url, dest, timeout=args.timeout, overwrite=args.overwrite)
        rec["kind"] = k
        records.append(rec)

    manifest = {
        "gse": gse,
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": args.kind,
        "pattern": args.pattern,
        "files": records,
    }
    manifest_path = gse_dir / "download_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] {len(records)} file(s) verified. Manifest written to: {manifest_path}")


if __name__ == "__main__":
    main()
