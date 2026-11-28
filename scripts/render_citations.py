#!/usr/bin/env python3
"""Render draft traceability anchors ([P01-p3-s2]) into formal citations & references.

Features:
- Blocks rendering if unresolved [MATERIAL GAP...] markers remain (unless --allow-gap).
- Validates every cited Pxx exists in meta.json (exits non-zero on dangling citations).
- Merges adjacent or semicolon-separated anchors into clean clusters:
  - numeric style: [1, 2] + numbered reference list
  - apa style: (Author1, 2024; Author2, 2025) + alphabetical reference list
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

GAP_RE = re.compile(r"\[MATERIAL\s+GAP[^\]]*\]", re.IGNORECASE)
SINGLE_ID_RE = re.compile(r"P(\d+)(?:-p\d+)?(?:-s\d+)?", re.IGNORECASE)
# Matches one or more consecutive bracketed anchor groups, e.g.:
# [P01-p3-s2], [P01-p3][P02-p5], [P01-p3; P02-p5]
CLUSTER_RE = re.compile(
    r"(?:\[\s*P\d+(?:-p\d+)?(?:-s\d+)?(?:\s*[;,]\s*P\d+(?:-p\d+)?(?:-s\d+)?)*\s*\])+",
    re.IGNORECASE,
)


def normalize_id(raw_num: str) -> str:
    n = int(raw_num)
    return f"P{n:03d}"


def format_reference_entry(pid: str, info: dict) -> str:
    authors = (info.get("authors") or info.get("short_author") or pid).strip()
    year = str(info.get("year") or "n.d.").strip()
    title = (info.get("title") or pid).strip()
    venue = (info.get("venue") or "").strip()
    doi_or_url = (info.get("doi_or_url") or "").strip()

    parts = [f"{authors} ({year}). {title}."]
    if venue:
        parts.append(f"*{venue}*.")
    if doi_or_url:
        parts.append(doi_or_url)
    return " ".join(parts)


def format_apa_inline(pid: str, info: dict) -> str:
    short_author = (info.get("short_author") or info.get("authors") or pid).strip()
    if "," in short_author and "et al." not in short_author:
        short_author = short_author.split(",")[0].strip()
    year = str(info.get("year") or "n.d.").strip()
    return f"{short_author}, {year}"


def main() -> int:
    parser = argparse.ArgumentParser(description="将草稿中的 [Pxx-pY-sZ] 锚点渲染为正式引用与参考文献表")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--input", required=True, help="输入草稿路径（相对课题目录或绝对路径）")
    parser.add_argument("--output", required=True, help="输出终稿路径（相对课题目录或绝对路径）")
    parser.add_argument(
        "--style",
        choices=("numeric", "apa"),
        default="numeric",
        help="引用风格：numeric ([1]) 或 apa ((Author, Year))",
    )
    parser.add_argument("--allow-gap", action="store_true", help="允许草稿保留 [MATERIAL GAP]（默认拦截）")
    parser.add_argument("--ref-heading", default=None, help="自定义参考文献标题（默认按风格自动选择）")
    parser.add_argument("--no-update-meta", action="store_true", help="不回写 meta.json 的 usage_status 与总目录 HTML")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    meta_path = root / "meta.json"
    if not meta_path.exists():
        print(f"ERROR: 找不到元数据文件 {meta_path}", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    if not in_path.is_absolute():
        in_path = (root / in_path).resolve()
    if not in_path.exists():
        print(f"ERROR: 找不到输入草稿 {in_path}", file=sys.stderr)
        return 1

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = (root / out_path).resolve()

    text = in_path.read_text(encoding="utf-8")

    gaps = GAP_RE.findall(text)
    if gaps and not args.allow_gap:
        print(f"ERROR: 检测到 {len(gaps)} 处未解决的 [MATERIAL GAP] 标记，已拦截渲染：", file=sys.stderr)
        for g in gaps:
            print(f"  - {g}", file=sys.stderr)
        return 2

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    raw_papers: dict = meta.get("papers", {})
    papers: dict[str, dict] = {}
    for k, v in raw_papers.items():
        m = re.match(r"^P(\d+)$", k.strip(), re.IGNORECASE)
        key = normalize_id(m.group(1)) if m else k.strip().upper()
        papers[key] = v

    # Validate all referenced IDs first
    cited_order: list[str] = []
    dangling: list[str] = []
    for cluster in CLUSTER_RE.finditer(text):
        for m in SINGLE_ID_RE.finditer(cluster.group(0)):
            pid = normalize_id(m.group(1))
            if pid not in papers:
                if pid not in dangling:
                    dangling.append(pid)
            elif pid not in cited_order:
                cited_order.append(pid)

    if dangling:
        print(f"ERROR: 发现 {len(dangling)} 个未在 meta.json 登记的悬空引用编号：{', '.join(dangling)}", file=sys.stderr)
        return 3

    id_to_num = {pid: idx + 1 for idx, pid in enumerate(cited_order)}

    def replace_cluster(match: re.Match) -> str:
        pids: list[str] = []
        for m in SINGLE_ID_RE.finditer(match.group(0)):
            pid = normalize_id(m.group(1))
            if pid not in pids:
                pids.append(pid)
        if args.style == "numeric":
            nums = sorted(id_to_num[p] for p in pids)
            return "[" + ", ".join(str(n) for n in nums) + "]"
        items = [format_apa_inline(p, papers[p]) for p in pids]
        return "(" + "; ".join(items) + ")"

    rendered_body = CLUSTER_RE.sub(replace_cluster, text).rstrip()

    ref_heading = args.ref_heading or ("## 参考文献" if args.style == "numeric" else "## References")
    ref_lines: list[str] = ["", "", ref_heading, ""]
    if args.style == "numeric":
        for pid in cited_order:
            num = id_to_num[pid]
            ref_lines.append(f"[{num}] {format_reference_entry(pid, papers[pid])}")
    else:
        sorted_pids = sorted(
            cited_order,
            key=lambda p: (
                (papers[p].get("authors") or papers[p].get("short_author") or p).lower(),
                str(papers[p].get("year") or ""),
            ),
        )
        for pid in sorted_pids:
            ref_lines.append(f"- {format_reference_entry(pid, papers[pid])}")

    final_text = rendered_body + "\n".join(ref_lines) + "\n"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(final_text, encoding="utf-8")

    uncited = [pid for pid in sorted(papers.keys()) if pid not in id_to_num]
    unexplained: list[str] = []

    if not args.no_update_meta:
        changed = False
        for raw_k, rec in raw_papers.items():
            if not isinstance(rec, dict):
                continue
            m = re.match(r"^P(\d+)$", raw_k.strip(), re.IGNORECASE)
            norm_k = normalize_id(m.group(1)) if m else raw_k.strip().upper()
            if norm_k in id_to_num:
                if rec.get("usage_status") != "cited":
                    rec["usage_status"] = "cited"
                    changed = True
            else:
                # Check if paper was included/carded/cleaned yet has no recorded disposition
                was_active = (
                    str(rec.get("screen_status") or "").lower() == "included"
                    or bool(rec.get("md_file"))
                    or (root / "03_cards" / f"{norm_k}.md").exists()
                )
                if was_active and not str(rec.get("usage_status") or "").strip():
                    unexplained.append(norm_k)

        if changed:
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            script_dir = Path(__file__).resolve().parent
            if str(script_dir) not in sys.path:
                sys.path.insert(0, str(script_dir))
            import render_catalog as rcat  # noqa: E402

            cat_path, _ = rcat.render_catalog_html(root, meta)
            print(f"  - 已同步刷新总目录：{cat_path}")
        except Exception as e:
            print(f"[warn] 刷新参考文献总目录失败：{e}", file=sys.stderr)

    print(f"渲染成功：{out_path}")
    print(f"  - 引用风格：{args.style}")
    print(f"  - 已引用文献：{len(cited_order)} 篇（{', '.join(cited_order) if cited_order else '无'}）")
    if uncited:
        print(f"  - 库中未引用文献：{len(uncited)} 篇（{', '.join(uncited)}）")
    if unexplained:
        print(
            f"[warn] 以下 {len(unexplained)} 篇已入选/抽卡文献未在正文引用且未填写去向（usage_status / usage_note）："
            f"{', '.join(unexplained)}。请在 05_outline.md 与 meta.json 补全去向并刷新总目录，避免静默丢弃。",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
