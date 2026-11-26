#!/usr/bin/env python3
"""Losslessly organize a topic's 01_raw/ directory into the standard 4-folder layout:

  01_raw/
  ├── papers/          # Deduplicated curated full-text files named P001.xml / P001.pdf
  ├── manual_drop/     # Drop zone for manually downloaded PDFs (auto-ingested on next run)
  ├── exports/         # Original database search exports (PubMed/Wanfang/SinoMed/RIS/NBIB)
  ├── _archive/        # Lossless archive of duplicates, excluded pool files, JSON caches & old logs
  └── 待人工下载清单.html  # One-click interactive browser checklist for remaining pending papers

Also moves any stray .py scripts from topic root into _scripts/.
Zero files are ever deleted; duplicates and excluded papers are moved to _archive/.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

# Allow importing build_paper_links / write_todo_md_and_html from sibling fetch_fulltext.py
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import render_catalog as rcat  # noqa: E402
import render_checklist as rc  # noqa: E402


def norm_doi(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s)
    s = re.sub(r"^doi:\s*", "", s)
    return s.rstrip(".,;)")


def norm_txt(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def unique_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suf = dest.stem, dest.suffix
    i = 2
    while True:
        cand = dest.with_name(f"{stem}_dup{i}{suf}")
        if not cand.exists():
            return cand
        i += 1


def safe_move(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() == dst.resolve():
        return dst
    final = unique_dest(dst)
    shutil.move(str(src), str(final))
    return final


def is_search_export_xml(p: Path, root: Path) -> bool:
    rel = p.relative_to(root).as_posix().lower()
    name = p.name.lower()
    if "search_exports/" in rel or "exports/" in rel:
        return True
    if name.startswith("pubmed_") or "batch_" in name:
        return True
    return False


def is_valid_pdf_file(p: Path) -> bool:
    try:
        head = p.read_bytes()[:16]
        return head.lstrip().startswith(b"%PDF") and p.stat().st_size >= 10000
    except Exception:
        return False


def extract_pdf_page1_dois(p: Path) -> list[str]:
    try:
        import pymupdf

        doc = pymupdf.open(p)
        txt = doc[0].get_text("text") if doc.page_count > 0 else ""
        doc.close()
        return [norm_doi(d) for d in re.findall(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", txt)]
    except Exception:
        return []


def extract_xml_dois(p: Path) -> list[str]:
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")[:10000]
        raw = re.findall(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9<]+", txt)
        return [norm_doi(d.split("<")[0]) for d in raw]
    except Exception:
        return []


def build_lookups(papers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    by_path: dict[str, str] = {}
    by_doi: dict[str, str] = {}
    by_pmcid: dict[str, str] = {}
    by_pmid: dict[str, str] = {}
    by_legacy: dict[str, str] = {}
    title_exact: dict[str, str] = {}
    title_list: list[tuple[str, str]] = []

    for pid, info in papers.items():
        if not isinstance(info, dict):
            continue
        for rf in [info.get("raw_file")] + list(info.get("raw_files") or []):
            if rf:
                by_path[str(rf).replace("\\", "/").lower()] = pid
        d = norm_doi(str(info.get("doi") or info.get("doi_or_url") or ""))
        if d:
            by_doi[d] = pid
        pmcid = str(info.get("pmcid") or "").strip().upper()
        if pmcid:
            by_pmcid[pmcid] = pid
        pmid = str(info.get("pmid") or "").strip()
        if pmid:
            by_pmid[pmid] = pid
        for lid in info.get("legacy_ids") or []:
            l = str(lid).strip()
            if l and not l.startswith("目录:"):
                by_legacy[l.upper()] = pid
        for t in [info.get("title")] + list(info.get("alternate_titles") or []):
            nt = norm_txt(str(t or ""))
            if len(nt) >= 8:
                title_exact[nt] = pid
                title_list.append((nt, pid))

    return {
        "by_path": by_path,
        "by_doi": by_doi,
        "by_pmcid": by_pmcid,
        "by_pmid": by_pmid,
        "by_legacy": by_legacy,
        "title_exact": title_exact,
        "title_list": title_list,
    }


def match_paper_file(
    p: Path,
    root: Path,
    lookups: dict[str, Any],
    explicit_map: dict[str, str],
) -> tuple[str | None, str]:
    rel = p.relative_to(root).as_posix()
    low_name = p.name.lower()

    # 1. Exact path already recorded in meta.json
    if rel.lower() in lookups["by_path"]:
        return lookups["by_path"][rel.lower()], "meta_path"

    # 2. Already normalized filename inside papers/ (e.g. P001.pdf or P001.xml)
    m_cur = re.fullmatch(r"(P\d{3,})", p.stem, re.IGNORECASE)
    if m_cur:
        cand = m_cur.group(1).upper()
        # Only trust if inside papers/ or manual_drop/
        if "01_raw/papers/" in rel.lower():
            return cand, "already_canonical"

    # 3. Explicit user/verified filename map
    if low_name in explicit_map:
        return explicit_map[low_name], "explicit_map"

    # 4. Exact PMCID filename -> ONLY match by PMCID (prevent false matches)
    if re.fullmatch(r"PMC\d+", p.stem, re.IGNORECASE):
        pid = lookups["by_pmcid"].get(p.stem.upper())
        return (pid, "exact_pmcid") if pid else (None, "excluded_broad_pmc")

    # 5. Pure numeric PMID filename (e.g. 25684914.pdf or 25069909.xml)
    if re.fullmatch(r"\d{6,10}", p.stem):
        pid = lookups["by_pmid"].get(p.stem)
        if pid:
            return pid, "exact_pmid_name"

    # 6. DOI encoded in filename (e.g. P016_10.1000_example.12345)
    m_doi = re.search(r"(10\.\d{4,9})_([A-Za-z0-9._()-]+)", p.stem)
    if m_doi:
        cand = norm_doi(f"{m_doi.group(1)}/{m_doi.group(2)}")
        if cand in lookups["by_doi"]:
            return lookups["by_doi"][cand], "doi_in_name"

    # 7. Legacy ID prefix (e.g. P16_..., C49_...)
    m_leg = re.match(r"^([PC]\d+)[_\.]", p.stem, re.IGNORECASE)
    if m_leg and m_leg.group(1).upper() in lookups["by_legacy"]:
        return lookups["by_legacy"][m_leg.group(1).upper()], f"legacy({m_leg.group(1)})"

    # 8. Filename title match (strip trailing _作者名)
    stem_clean = re.sub(r"_[\u4e00-\u9fff]{2,4}$", "", p.stem)
    ns = norm_txt(stem_clean)
    if ns in lookups["title_exact"]:
        return lookups["title_exact"][ns], "exact_title_name"
    if len(ns) >= 14:
        for nt, tpid in lookups["title_list"]:
            if len(nt) >= 14 and (ns in nt or nt in ns):
                return tpid, "substr_title_name"

    # 9. Exact DOI extracted from PDF page 1 or XML header
    dois = extract_pdf_page1_dois(p) if p.suffix.lower() == ".pdf" else extract_xml_dois(p)
    for d in dois:
        if d in lookups["by_doi"]:
            return lookups["by_doi"][d], f"content_doi({d})"

    return None, "unlisted"


def remove_empty_dirs(base: Path, preserve: set[Path]) -> None:
    for d in sorted((x for x in base.rglob("*") if x.is_dir()), key=lambda x: len(x.parts), reverse=True):
        if d.resolve() in preserve:
            continue
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass


def build_pending_html(raw: Path, papers: dict[str, dict[str, Any]]) -> tuple[int, int]:
    """Generate 01_raw/待人工下载清单.html via shared Skill template (assets/pending_checklist_template.html)."""
    rows = rc.rows_from_meta(papers)
    return rc.render_checklist_html(
        raw / "待人工下载清单.html",
        rows,
        title="待人工下载清单（统一 Pxxx 编号）",
        storage_seed=str(raw),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="将 01_raw/ 无损整理为标准 4 文件夹（papers / manual_drop / exports / _archive）")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--explicit-map", help="可选 JSON 映射文件（lowercase filename -> Pxxx）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不移动文件")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    raw = root / "01_raw"
    meta_path = root / "meta.json"
    if not raw.exists() or not meta_path.exists():
        print("ERROR: 缺少 01_raw/ 或 meta.json", file=sys.stderr)
        return 1

    explicit_map: dict[str, str] = {}
    if args.explicit_map:
        raw_map = json.loads(Path(args.explicit_map).read_text(encoding="utf-8"))
        explicit_map = {k.lower(): v for k, v in raw_map.items()}

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    papers: dict[str, dict[str, Any]] = meta.get("papers", {})
    lookups = build_lookups(papers)

    papers_dir = raw / "papers"
    manual_drop_dir = raw / "manual_drop"
    exports_dir = raw / "exports"
    archive_dir = raw / "_archive"
    scripts_dir = root / "_scripts"

    if not args.dry_run:
        for d in (papers_dir, manual_drop_dir, exports_dir, archive_dir, scripts_dir):
            d.mkdir(parents=True, exist_ok=True)

    # 1. Scan all paper files (PDF, article XML, and meta-referenced HTML) outside exports/ and _archive/
    matched_by_pid: dict[str, list[Path]] = {}
    unlisted_files: list[tuple[Path, str]] = []

    for ext in ("*.pdf", "*.xml", "*.html"):
        for p in sorted(raw.rglob(ext)):
            rel = p.relative_to(raw).as_posix()
            if rel.startswith("_archive/") or rel.startswith("exports/"):
                continue
            if p.suffix.lower() == ".xml" and is_search_export_xml(p, root):
                continue
            if p.suffix.lower() == ".html":
                full_rel = p.relative_to(root).as_posix().lower()
                if full_rel in lookups["by_path"]:
                    matched_by_pid.setdefault(lookups["by_path"][full_rel], []).append(p)
                continue
            pid, reason = match_paper_file(p, root, lookups, explicit_map)
            if pid and pid in papers:
                matched_by_pid.setdefault(pid, []).append(p)
            else:
                unlisted_files.append((p, reason))

    # 2. Move matched papers into 01_raw/papers/Pxxx.{xml,pdf,html}; move duplicates to _archive/duplicates/
    moved_papers = 0
    moved_dups = 0
    for pid, files in sorted(matched_by_pid.items()):
        xmls = sorted((f for f in files if f.suffix.lower() == ".xml"), key=lambda x: x.stat().st_size, reverse=True)
        pdfs = sorted((f for f in files if f.suffix.lower() == ".pdf"), key=lambda x: x.stat().st_size, reverse=True)
        htmls = sorted((f for f in files if f.suffix.lower() == ".html"), key=lambda x: x.stat().st_size, reverse=True)

        kept_rels: list[str] = []
        for ext_name, group in (("xml", xmls), ("pdf", pdfs), ("html", htmls)):
            if group:
                best = group[0]
                dst = papers_dir / f"{pid}.{ext_name}"
                if not args.dry_run:
                    safe_move(best, dst)
                kept_rels.append(f"01_raw/papers/{pid}.{ext_name}")
                moved_papers += 1
                for extra in group[1:]:
                    if not args.dry_run:
                        safe_move(extra, archive_dir / "duplicates" / f"{pid}_{extra.name}")
                    moved_dups += 1

        if kept_rels:
            papers[pid]["raw_file"] = kept_rels[0]  # XML > PDF > HTML!
            papers[pid]["raw_files"] = kept_rels
            papers[pid]["fulltext_status"] = "available"

    # 3. Move unlisted / excluded pool papers to _archive/excluded_pool_papers/
    moved_excluded = 0
    for p, reason in unlisted_files:
        if not args.dry_run and p.exists():
            sub = "excluded_broad_pmc" if reason == "excluded_broad_pmc" else "unlisted_papers"
            safe_move(p, archive_dir / sub / p.name)
        moved_excluded += 1

    # 4. Move database search exports into 01_raw/exports/
    export_dir_names = {"search_exports", "db_exports", "cn_exports"}
    moved_exports = 0
    for name in export_dir_names:
        d = raw / name
        if d.exists() and d.is_dir():
            for f in sorted(d.rglob("*")):
                if f.is_file():
                    rel_sub = f.relative_to(d)
                    if not args.dry_run:
                        safe_move(f, exports_dir / name / rel_sub)
                    moved_exports += 1

    # 5. Move remaining clutter (old logs, API JSON caches, stray root files) to _archive/
    moved_archive = 0
    keep_root_names = {"待人工下载清单.html", "参考文献总目录.html"}
    keep_top_dirs = {"papers", "manual_drop", "exports", "_archive"}

    for item in sorted(raw.iterdir()):
        if item.is_dir() and item.name in keep_top_dirs:
            continue
        if item.is_file() and item.name in keep_root_names:
            continue
        if item.is_file():
            if not args.dry_run:
                safe_move(item, archive_dir / "old_logs_and_lists" / item.name)
            moved_archive += 1
        elif item.is_dir():
            for f in sorted(item.rglob("*")):
                if not f.is_file():
                    continue
                rel_sub = f.relative_to(item)
                if f.suffix.lower() == ".json":
                    target = archive_dir / "api_cache" / item.name / rel_sub
                else:
                    target = archive_dir / "old_logs_and_lists" / item.name / rel_sub
                if not args.dry_run:
                    safe_move(f, target)
                moved_archive += 1

    # 6. Move stray .py scripts from topic root into _scripts/ and clean __pycache__
    moved_scripts = 0
    for pyf in sorted(root.glob("*.py")):
        if not args.dry_run:
            safe_move(pyf, scripts_dir / pyf.name)
        moved_scripts += 1
    pycache = root / "__pycache__"
    if pycache.exists() and not args.dry_run:
        shutil.rmtree(pycache, ignore_errors=True)

    # Clean empty dirs inside 01_raw (preserving the 4 standard folders)
    if not args.dry_run:
        preserve = {papers_dir.resolve(), manual_drop_dir.resolve(), exports_dir.resolve(), archive_dir.resolve()}
        remove_empty_dirs(raw, preserve)

    # 7. Sync fulltext_status for any paper whose raw_file no longer exists (safety check)
    avail_cnt = 0
    for pid, info in papers.items():
        if not isinstance(info, dict):
            continue
        rfs = [rf for rf in (info.get("raw_files") or ([info.get("raw_file")] if info.get("raw_file") else [])) if rf]
        if not args.dry_run:
            valid_rfs = [rf for rf in rfs if (root / rf).exists()]
            info["raw_files"] = valid_rfs
            info["raw_file"] = valid_rfs[0] if valid_rfs else ""
            info["fulltext_status"] = "available" if valid_rfs else "pending"
        if info.get("fulltext_status") == "available":
            avail_cnt += 1

    if not args.dry_run:
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_pending, core_pending = build_pending_html(raw, papers)
        rcat.render_catalog_html(root, meta)
    else:
        total_pending = len(papers) - avail_cnt
        core_pending = 0

    print(f"Organize {'[DRY-RUN] ' if args.dry_run else ''}complete for: {root.name}")
    print(f"  Curated papers matched : {len(matched_by_pid)} / {len(papers)} (total available: {avail_cnt})")
    print(f"  Files in 01_raw/papers : {moved_papers} (duplicates archived: {moved_dups})")
    print(f"  Excluded/unlisted      : {moved_excluded} -> 01_raw/_archive/")
    print(f"  Exports consolidated   : {moved_exports} -> 01_raw/exports/")
    print(f"  Old logs/cache archived: {moved_archive} -> 01_raw/_archive/")
    print(f"  Root scripts moved     : {moved_scripts} -> _scripts/")
    if not args.dry_run:
        print(f"  Pending checklist      : {raw / '待人工下载清单.html'} (core={core_pending}, total={total_pending})")
        print(f"  Reference catalog      : {raw / '参考文献总目录.html'} (total={len(papers)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
