#!/usr/bin/env python3
"""Reusable generator for 01_raw/参考文献总目录.html (dual-track ratings catalog).

Single source of truth shared by register_papers.py, organize_raw.py, and CLI usage:
  py -3 render_catalog.py <topic_dir>

Displays all papers registered in meta.json with dual-track ratings:
  - Track 1 (Source Authority): T1 / T2 / T3 / unrated + authority_reason
  - Track 2 (Topic Importance): S / A / B / C / unrated + importance_score + importance_reason
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
TEMPLATE_PATH = SKILL_DIR / "assets" / "catalog_template.html"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import render_checklist as rc  # noqa: E402

IMP_TIER_BASE = {"S": 95, "A": 82, "B": 65, "C": 40, "UNRATED": 0}
AUTH_RANK = {"T1": 100, "T2": 70, "T3": 40, "UNRATED": 10}


def normalize_imp_tier(raw: str) -> str:
    v = (raw or "").strip().upper()
    return v if v in ("S", "A", "B", "C") else "UNRATED"


def normalize_auth(raw: str) -> str:
    v = (raw or "").strip().upper()
    return v if v in ("T1", "T2", "T3") else "UNRATED"


def compute_imp_rank(tier_key: str, score: int, auth_rank: int) -> int:
    if score > 0:
        return 1000 + score
    if tier_key in ("S", "A", "B", "C"):
        return 1000 + IMP_TIER_BASE[tier_key]
    return auth_rank


def short_author(info: dict[str, Any]) -> str:
    sa = str(info.get("short_author") or "").strip()
    if sa and sa.lower() != "unknown":
        return sa[:24]
    authors = str(info.get("authors") or "").strip()
    if not authors:
        return "-"
    return re.split(r"[;,；，]", authors)[0].strip()[:24]


def build_catalog_items(root: Path, papers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for pid in sorted(papers.keys()):
        info = papers[pid]
        if not isinstance(info, dict):
            continue
        title = str(info.get("title") or "").strip()
        lang = "zh" if (str(info.get("lang") or "").lower() == "zh" or re.search(r"[\u4e00-\u9fff]", title)) else "en"
        sc_raw = str(info.get("screen_status") or "").strip().lower()
        screen_key = sc_raw if sc_raw in ("included", "excluded") else "unscreened"

        raw_file = str(info.get("raw_file") or "").strip()
        local_rel = ""
        if raw_file and (root / raw_file).exists():
            # Link relative to 01_raw/
            rf_posix = raw_file.replace("\\", "/")
            local_rel = rf_posix[len("01_raw/") :] if rf_posix.startswith("01_raw/") else f"../{rf_posix}"
        ft_key = "available" if (info.get("fulltext_status") == "available" and local_rel) else "pending"

        tier_key = normalize_imp_tier(str(info.get("importance_tier") or ""))
        try:
            imp_score = int(info.get("importance_score") or 0)
        except (ValueError, TypeError):
            imp_score = 0

        auth_key = normalize_auth(str(info.get("authority") or ""))
        auth_rank = AUTH_RANK[auth_key]
        imp_rank = compute_imp_rank(tier_key, imp_score, auth_rank)

        reason_parts: list[str] = []
        if info.get("screen_group"):
            reason_parts.append(f"分组：{info['screen_group']}")
        if info.get("importance_reason"):
            reason_parts.append(str(info["importance_reason"]))
        elif info.get("screen_note"):
            reason_parts.append(str(info["screen_note"]))
        elif info.get("exclude_reason"):
            reason_parts.append(f"排除原因：{info['exclude_reason']}")

        links = [
            {"label": lbl, "url": url}
            for lbl, url in rc.build_paper_links(
                {
                    "doi": info.get("doi") or info.get("doi_or_url"),
                    "pmid": info.get("pmid"),
                    "title": title,
                    "lang": lang,
                }
            )
        ]

        yr = str(info.get("year") or "").strip()
        us_raw = str(info.get("usage_status") or "").strip().lower()
        usage_key = us_raw if us_raw in ("cited", "appendix", "superseded", "dropped") else "unset"
        usage_note = str(info.get("usage_note") or "").strip()[:200]
        items.append(
            {
                "id": pid,
                "lang": lang,
                "screen_key": screen_key,
                "ft_key": ft_key,
                "usage_key": usage_key,
                "usage_note": usage_note,
                "tier_key": tier_key,
                "imp_score": imp_score,
                "imp_rank": imp_rank,
                "auth_key": auth_key,
                "auth_rank": auth_rank,
                "year": yr,
                "year_num": rc.parse_year_num(yr),
                "first_author": short_author(info),
                "venue": str(info.get("venue") or info.get("journal") or "").strip(),
                "title": title,
                "reason": " | ".join(reason_parts)[:220],
                "auth_reason": str(info.get("authority_reason") or "").strip()[:140],
                "local_rel": local_rel,
                "links": links,
            }
        )
    return items


def render_catalog_html(root: Path, meta: dict[str, Any], out_html: Path | None = None) -> tuple[Path, int]:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"找不到总目录模板：{TEMPLATE_PATH}")

    papers = meta.get("papers") or {}
    items = build_catalog_items(root, papers)
    target = out_html or (root / "01_raw" / "参考文献总目录.html")
    topic = str(meta.get("topic") or root.name)
    title = f"参考文献总目录 — {topic}"
    subtitle = (
        "双轨评级总览：来源权威度（T1/T2/T3）× 课题重要度（S/A/B/C 与评分）。"
        "筛选项点一下获得彩色边框激活，再点一下变灰取消。"
    )
    safe_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = (
        tpl.replace("{{TITLE}}", html_mod.escape(title))
        .replace("{{SUBTITLE}}", html_mod.escape(subtitle))
        .replace("{{ROWS_JSON}}", safe_json)
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")
    return target, len(items)


def main() -> int:
    parser = argparse.ArgumentParser(description="按 Skill 模板生成/刷新 01_raw/参考文献总目录.html")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--out", help="自定义输出路径（默认 <topic_dir>/01_raw/参考文献总目录.html）")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    meta_path = root / "meta.json"
    if not meta_path.exists():
        raise SystemExit(f"ERROR: 找不到 {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    out_path = Path(args.out).resolve() if args.out else None
    target, total = render_catalog_html(root, meta, out_html=out_path)
    print(f"[ok] 已生成参考文献总目录：{target}（共 {total} 篇）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
