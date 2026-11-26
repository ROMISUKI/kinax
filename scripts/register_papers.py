#!/usr/bin/env python3
"""Single-source-of-truth paper registrar & deduplicator for meta.json.

Prevents multi-harness / multi-round ID collisions (P01 vs C01 vs P001) by:
  - Deduplicating incoming CSV/JSON paper lists via DOI -> PMID -> normalized title
  - Assigning globally unique 3-digit zero-padded IDs (P001, P002, ...)
  - Preserving legacy IDs in `legacy_ids` for full traceability
  - Distinguishing language via `lang` ("en" / "zh") instead of separate prefixes
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any


def normalize_doi(raw: str) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().lower().rstrip(".")


def normalize_title(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", raw.lower())


def extract_title_numbers(raw: str) -> list[str]:
    s = (raw or "").lower()
    nums = re.findall(r"\d+", s)
    romans = re.findall(r"\b(?:part|study|phase|stage|report)\s*(i{1,3}|iv|v|vi{0,3}|[1-9])\b", s)
    return nums + romans


def find_near_duplicate(nt: str, raw_title: str, by_title: dict[str, str], papers: dict[str, dict[str, Any]]) -> tuple[str, float] | None:
    if len(nt) < 16:
        return None
    nums = extract_title_numbers(raw_title)
    best_pid = ""
    best_sim = 0.0
    for existing_nt, pid in by_title.items():
        if abs(len(existing_nt) - len(nt)) > max(12, int(max(len(existing_nt), len(nt)) * 0.15)):
            continue
        existing_title = str((papers.get(pid) or {}).get("title") or "")
        if extract_title_numbers(existing_title) != nums:
            continue
        sim = difflib.SequenceMatcher(None, nt, existing_nt).ratio()
        if sim >= 0.90 and sim > best_sim:
            best_sim = sim
            best_pid = pid
    return (best_pid, best_sim) if best_pid else None


def detect_lang(title: str, explicit: str = "") -> str:
    if explicit:
        low = explicit.strip().lower()
        if low in {"zh", "cn", "chinese", "中文"}:
            return "zh"
        if low in {"en", "english", "英文"}:
            return "en"
    if re.search(r"[\u4e00-\u9fff]", title or ""):
        return "zh"
    return "en"


def next_paper_num(papers: dict[str, Any]) -> int:
    max_num = 0
    for k in papers.keys():
        m = re.match(r"^P(\d+)$", k.strip(), re.IGNORECASE)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def build_index(papers: dict[str, dict[str, Any]]) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    by_doi: dict[str, str] = {}
    by_pmid: dict[str, str] = {}
    by_title: dict[str, str] = {}
    for pid, info in papers.items():
        if not isinstance(info, dict):
            continue
        d = normalize_doi(str(info.get("doi") or info.get("doi_or_url") or ""))
        if d:
            by_doi[d] = pid
        pm = str(info.get("pmid") or "").strip()
        if pm:
            by_pmid[pm] = pid
        nt = normalize_title(str(info.get("title") or ""))
        if len(nt) >= 8:
            by_title[nt] = pid
    return by_doi, by_pmid, by_title


def load_rows(src: Path) -> list[dict[str, str]]:
    if src.suffix.lower() == ".json":
        data = json.loads(src.read_text(encoding="utf-8"))
        items = data.get("papers", data)
        out: list[dict[str, str]] = []
        if isinstance(items, dict):
            for k, v in items.items():
                if isinstance(v, dict):
                    row = {str(kk): str(vv) for kk, vv in v.items() if vv is not None}
                    row.setdefault("legacy_id", str(k))
                    out.append(row)
        elif isinstance(items, list):
            for v in items:
                if isinstance(v, dict):
                    out.append({str(kk): str(vv) for kk, vv in v.items() if vv is not None})
        return out

    with src.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    parser = argparse.ArgumentParser(description="将外部检索/清单去重合并入 meta.json 并分配唯一 Pxxx 编号")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--from", dest="sources", nargs="+", required=True, help="一个或多个 CSV/JSON 文献清单")
    parser.add_argument("--dry-run", action="store_true", help="仅预览新增与去重数量，不写回 meta.json")
    parser.add_argument("--allow-retracted", action="store_true", help="允许导入标记为已撤稿的文献（默认自动拦截）")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    meta_path = root / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        meta = {"topic": root.name, "mode": "report", "papers": {}}

    papers: dict[str, dict[str, Any]] = meta.setdefault("papers", {})
    by_doi, by_pmid, by_title = build_index(papers)
    counter = next_paper_num(papers)

    added = 0
    merged = 0
    skipped_retracted = 0
    near_dup_warns = 0

    for raw_src in args.sources:
        src_path = Path(raw_src)
        if not src_path.is_absolute():
            src_path = (root / src_path).resolve()
        if not src_path.exists():
            print(f"[warn] 找不到输入文件：{src_path}", file=sys.stderr)
            continue

        for row in load_rows(src_path):
            title = (row.get("title") or row.get("Title") or row.get("题名") or row.get("Title-题名") or "").strip()
            doi = normalize_doi(row.get("doi") or row.get("DOI") or row.get("doi_or_url") or "")
            pmid = (row.get("pmid") or row.get("PMID") or "").strip()
            pmcid = (row.get("pmcid") or row.get("PMCID") or "").strip()
            authors = (row.get("authors") or row.get("Authors") or row.get("作者") or row.get("Author-作者") or "").strip()
            year = (row.get("year") or row.get("Year") or row.get("年份") or row.get("PubTime-发表时间") or "").strip()
            venue = (row.get("venue") or row.get("journal") or row.get("Journal") or row.get("期刊") or row.get("Source-文献来源") or "").strip()
            lang = detect_lang(title, row.get("lang") or "")
            legacy = (row.get("legacy_id") or row.get("id") or row.get("paper_id") or "").strip()
            raw_file = (row.get("raw_file") or row.get("existing_file") or row.get("file") or "").strip()
            authority = (row.get("authority") or "").strip()
            authority_reason = (row.get("authority_reason") or "").strip()
            importance_tier = (row.get("importance_tier") or "").strip().upper()
            imp_score_raw = (row.get("importance_score") or "").strip()
            importance_score = int(imp_score_raw) if imp_score_raw.isdigit() else None
            importance_reason = (row.get("importance_reason") or "").strip()
            screen_status = (row.get("screen_status") or row.get("decision") or "").strip().lower()
            if screen_status == "include":
                screen_status = "included"
            elif screen_status == "exclude":
                screen_status = "excluded"
            elif screen_status not in ("included", "excluded"):
                screen_status = ""
            screen_group = (row.get("screen_group") or "").strip()
            screen_note = (row.get("screen_note") or "").strip()
            exclude_reason = (row.get("exclude_reason") or "").strip()
            pub_type = (row.get("pub_type") or "").strip()
            is_preprint = str(row.get("is_preprint") or "").strip().upper()
            is_retracted = str(row.get("is_retracted") or "").strip().upper()

            if not title and not doi and not pmid:
                continue

            if not args.allow_retracted and (is_retracted == "Y" or "retract" in pub_type.lower()):
                skipped_retracted += 1
                print(f"[skip-retracted] 自动拦截已撤稿条目：{title[:80]}", file=sys.stderr)
                continue

            nt = normalize_title(title)
            existing_pid = (
                (by_doi.get(doi) if doi else None)
                or (by_pmid.get(pmid) if pmid else None)
                or (by_title.get(nt) if len(nt) >= 8 else None)
            )

            if existing_pid:
                merged += 1
                rec = papers[existing_pid]
                for field, val in [
                    ("doi", doi),
                    ("pmid", pmid),
                    ("pmcid", pmcid),
                    ("authors", authors),
                    ("year", year),
                    ("venue", venue),
                    ("raw_file", raw_file),
                    ("pub_type", pub_type),
                ]:
                    if val and not rec.get(field):
                        rec[field] = val
                if authority and rec.get("authority") in ("", None, "unrated"):
                    rec["authority"] = authority
                for extra_k, extra_v in [
                    ("authority_reason", authority_reason),
                    ("importance_tier", importance_tier),
                    ("importance_reason", importance_reason),
                    ("screen_status", screen_status),
                    ("screen_group", screen_group),
                    ("screen_note", screen_note),
                    ("exclude_reason", exclude_reason),
                ]:
                    if extra_v and not rec.get(extra_k):
                        rec[extra_k] = extra_v
                if importance_score is not None and not rec.get("importance_score"):
                    rec["importance_score"] = importance_score
                if is_preprint and not rec.get("is_preprint"):
                    rec["is_preprint"] = is_preprint
                if doi and not rec.get("doi_or_url"):
                    rec["doi_or_url"] = f"https://doi.org/{doi}"
                if legacy and legacy != existing_pid:
                    lids = rec.setdefault("legacy_ids", [])
                    if legacy not in lids:
                        lids.append(legacy)
                continue

            near = find_near_duplicate(nt, title, by_title, papers)
            if near:
                near_dup_warns += 1
                print(
                    f"[warn] 疑似重复 (sim={near[1]:.2f})：新条目《{title[:60]}》与已有 {near[0]}《{str(papers[near[0]].get('title') or '')[:60]}》高度相似，请人工/父代理复核（如预印本 vs 正式版）。",
                    file=sys.stderr,
                )

            pid = f"P{counter:03d}"
            counter += 1
            short_author = authors.split(",")[0].split(";")[0].strip() if authors else "Unknown"
            rec = {
                "lang": lang,
                "authors": authors or "待补全",
                "short_author": short_author,
                "year": year,
                "title": title or f"待补全 ({pid})",
                "venue": venue,
                "doi": doi,
                "pmid": pmid,
                "pmcid": pmcid,
                "doi_or_url": f"https://doi.org/{doi}" if doi else (row.get("source_url") or ""),
                "authority": authority or "unrated",
                "authority_reason": authority_reason,
                "importance_tier": importance_tier,
                "importance_score": importance_score if importance_score is not None else "",
                "importance_reason": importance_reason,
                "screen_status": screen_status,
                "screen_group": screen_group,
                "screen_note": screen_note,
                "exclude_reason": exclude_reason,
                "pub_type": pub_type,
                "is_preprint": is_preprint or "N",
                "raw_file": raw_file,
                "md_file": "",
                "fulltext_status": "available" if raw_file else "pending",
                "legacy_ids": [legacy] if legacy and legacy != pid else [],
            }
            papers[pid] = rec
            if doi:
                by_doi[doi] = pid
            if pmid:
                by_pmid[pmid] = pid
            if len(nt) >= 8:
                by_title[nt] = pid
            added += 1

    if not args.dry_run:
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            script_dir = Path(__file__).resolve().parent
            if str(script_dir) not in sys.path:
                sys.path.insert(0, str(script_dir))
            import render_catalog as rcat  # noqa: E402

            cat_path, _ = rcat.render_catalog_html(root, meta)
            print(f"[ok] 已自动刷新参考文献总目录：{cat_path}")
        except Exception as e:
            print(f"[warn] 自动刷新参考文献总目录失败：{e}", file=sys.stderr)

    extra = f"，拦截撤稿 {skipped_retracted} 条" if skipped_retracted else ""
    warn_txt = f"，疑似重复告警 {near_dup_warns} 条" if near_dup_warns else ""
    print(
        f"完成{' [dry-run]' if args.dry_run else ''}：新增 {added} 条，去重合并 {merged} 条{extra}{warn_txt}，meta.json 总计 {len(papers)} 条。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
