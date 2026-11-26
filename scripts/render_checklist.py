#!/usr/bin/env python3
"""Reusable HTML/Markdown generator for 01_raw/待人工下载清单.html.

Single source of truth shared by fetch_fulltext.py, organize_raw.py, and direct CLI usage:
  py -3 render_checklist.py <topic_dir>

Renders assets/pending_checklist_template.html with:
  - Large, high-hit-area checkboxes
  - Toggleable filter chips (active = bold border; inactive = obvious gray)
  - Built-in importance sorting (T1 -> T2 -> T3 -> unrated, then year desc, then ID asc)
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_DIR / "assets" / "pending_checklist_template.html"

AUTHORITY_RANK: dict[str, int] = {
    "T1": 100,
    "T2": 70,
    "T3": 40,
    "UNRATED": 10,
}


def normalize_doi(raw: str) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().rstrip(".,;)")


def safe_slug(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (text or "").strip())
    return cleaned.strip("._-")[:max_len] or "checklist"


def normalize_tier_key(authority: str) -> str:
    a = (authority or "").strip().upper()
    if a in ("T1", "T2", "T3"):
        return a
    return "UNRATED"


def compute_importance(tier_key: str, extra_core: bool = False, imp_score: int = 0) -> int:
    if imp_score > 0:
        return 1000 + imp_score
    base = AUTHORITY_RANK.get(tier_key, 10)
    return base + (5 if extra_core and tier_key == "T1" else 0)


def parse_year_num(year: str) -> int:
    m = re.search(r"(19|20)\d{2}", str(year or ""))
    return int(m.group(0)) if m else 0


def build_paper_links(r: dict[str, Any]) -> list[tuple[str, str]]:
    """Build clickable direct links (DOI / PubMed / Scholar / Wanfang / CNKI)."""
    links: list[tuple[str, str]] = []
    doi = normalize_doi(str(r.get("doi") or ""))
    pmid = str(r.get("pmid") or "").strip()
    title = str(r.get("title") or "").strip()
    lang = str(r.get("lang") or "").strip().upper()
    is_zh = lang == "ZH" or bool(re.search(r"[\u4e00-\u9fff]", title))

    if doi:
        links.append(("DOI", f"https://doi.org/{doi}"))
    if pmid:
        links.append(("PubMed", f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"))
    if title:
        q = urllib.parse.quote(title)
        if is_zh:
            links.append(("万方", f"https://s.wanfangdata.com.cn/paper?q={q}"))
            links.append(("知网", f"https://kns.cnki.net/kns8s/defaultresult/index?kw={q}"))
        else:
            links.append(("Scholar", f"https://scholar.google.com/scholar?q={q}"))
    return links


def normalize_checklist_items(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert raw row dicts (from fetch_fulltext or meta.json) into normalized template payload."""
    items: list[dict[str, Any]] = []
    for r in rows:
        title = str(r.get("title") or "").strip()
        lang_raw = str(r.get("lang") or "").strip().upper()
        lang = "ZH" if (lang_raw == "ZH" or re.search(r"[\u4e00-\u9fff]", title)) else "EN"
        tier_key = normalize_tier_key(str(r.get("authority") or ""))
        extra_core = bool(r.get("is_core_boost"))
        try:
            imp_score = int(r.get("importance_score") or 0)
        except (ValueError, TypeError):
            imp_score = 0
        links_tuples = build_paper_links(
            {"doi": r.get("doi"), "pmid": r.get("pmid"), "title": title, "lang": lang}
        )
        links = [{"label": lbl, "url": url} for lbl, url in links_tuples]
        year_str = str(r.get("year") or "").strip()
        items.append(
            {
                "id": str(r.get("id") or "").strip(),
                "lang": lang,
                "tier_key": tier_key,
                "importance": compute_importance(tier_key, extra_core=extra_core, imp_score=imp_score),
                "year": year_str,
                "year_num": parse_year_num(year_str),
                "journal": str(r.get("journal") or r.get("venue") or "").strip(),
                "title": title,
                "reason": str(r.get("reason") or "").strip()[:160],
                "links": links,
                "primary_url": links[0]["url"] if links else "",
            }
        )
    return items


def render_checklist_html(
    out_html: Path,
    rows: list[dict[str, Any]],
    *,
    title: str = "待人工下载清单（统一 Pxxx 编号）",
    subtitle: str = "下载好的 PDF 直接丢进 <code>01_raw/manual_drop/</code>，运行 <code>organize_raw.py</code> 即可自动认领改名并移入 <code>01_raw/papers/</code>。",
    storage_seed: str = "",
) -> tuple[int, int]:
    """Render HTML from assets/pending_checklist_template.html. Returns (total_count, t1_count)."""
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"找不到清单模板：{TEMPLATE_PATH}")

    items = normalize_checklist_items(rows)
    storage_key = "manual_todo_v2_" + safe_slug(storage_seed or str(out_html.parent), 36)
    safe_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")

    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = (
        tpl.replace("{{TITLE}}", html_mod.escape(title))
        .replace("{{SUBTITLE}}", subtitle)
        .replace("{{STORAGE_KEY}}", json.dumps(storage_key, ensure_ascii=False))
        .replace("{{ROWS_JSON}}", safe_json)
    )
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(rendered, encoding="utf-8")

    t1_cnt = sum(1 for it in items if it["tier_key"] == "T1")
    return len(items), t1_cnt


def rows_from_meta(papers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for pid in sorted(papers.keys()):
        info = papers[pid]
        if not isinstance(info, dict):
            continue
        if info.get("fulltext_status") == "available" and info.get("raw_file"):
            continue
        auth_val = str(info.get("authority") or "unrated").strip()
        imp_tier = str(info.get("importance_tier") or "").strip().upper()
        try:
            imp_score = int(info.get("importance_score") or 0)
        except (ValueError, TypeError):
            imp_score = 0
        src_lists = [str(x) for x in (info.get("source_lists") or []) if x]
        src_joined = " ".join(src_lists).lower()
        is_core_boost = "core" in src_joined or "priority" in src_joined or "核心" in src_joined
        auth_label = "待评级" if auth_val.lower() in ("", "unrated") else auth_val
        reason_parts = []
        if imp_tier in ("S", "A", "B", "C"):
            reason_parts.append(f"重要度:{imp_tier}级" + (f"({imp_score})" if imp_score else ""))
        reason_parts.append(f"权威度:{auth_label}")
        if src_lists:
            reason_parts.append("来源:" + ", ".join(src_lists[:2]))
        if info.get("is_preprint") == "Y":
            reason_parts.append("预印本")
        rows.append(
            {
                "id": pid,
                "lang": info.get("lang") or "",
                "year": info.get("year") or "",
                "journal": info.get("venue") or info.get("journal") or "",
                "title": info.get("title") or "",
                "doi": info.get("doi") or info.get("doi_or_url") or "",
                "pmid": info.get("pmid") or "",
                "authority": auth_val,
                "importance_score": imp_score,
                "is_core_boost": is_core_boost,
                "reason": " | ".join(reason_parts),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="使用 Skill 内置模板直接生成/刷新课题的 01_raw/待人工下载清单.html")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--out", help="自定义输出 HTML 路径（默认 <topic_dir>/01_raw/待人工下载清单.html）")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    meta_path = root / "meta.json"
    if not meta_path.exists():
        raise SystemExit(f"ERROR: 找不到 {meta_path}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    papers = meta.get("papers") or {}
    rows = rows_from_meta(papers)
    out_html = Path(args.out).resolve() if args.out else (root / "01_raw" / "待人工下载清单.html")
    total, t1_cnt = render_checklist_html(
        out_html,
        rows,
        title=f"待人工下载清单 — {meta.get('topic') or root.name}",
        storage_seed=str(root / "01_raw"),
    )
    print(f"[ok] 已按 Skill 模板刷新清单：{out_html}（待补 {total} 篇，核心 T1 {t1_cnt} 篇）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
