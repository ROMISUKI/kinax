#!/usr/bin/env python3
"""Add stable traceability anchors ([P001-p3-s2] or [P001-s2]) to cleaned Markdown files.

Idempotent: paragraphs already ending with an anchor are preserved unchanged.
Also registers placeholder entries in meta.json for newly discovered Pxxx files
without overwriting existing metadata.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PAPER_ID_RE = re.compile(r"^(P\d+)", re.IGNORECASE)
ANCHOR_SUFFIX_RE = re.compile(r"\s*\[P\d+(?:-p\d+)?-s\d+\]\s*$", re.IGNORECASE)
PAGE_MARKER_PATTERNS = (
    re.compile(r"^\s*<!--\s*page\s*[:=]?\s*(\d+)\s*-->\s*$", re.IGNORECASE),
    re.compile(r"^\s*\[?\s*page\s*[:#]?\s*(\d+)\s*\]?\s*$", re.IGNORECASE),
    re.compile(r"^\s*-{2,}\s*page\s*(\d+)\s*-{2,}\s*$", re.IGNORECASE),
    re.compile(r"^\s*第\s*(\d+)\s*页\s*$"),
)


def extract_paper_id(filename: str, pad: int = 0) -> str | None:
    m = PAPER_ID_RE.match(filename)
    if not m:
        return None
    raw = m.group(1).upper()
    digits = raw[1:]
    num = int(digits)
    width = pad if pad > 0 else (len(digits) if len(digits) >= 3 else 2)
    return f"P{num:0{width}d}"


def detect_page_marker(line: str) -> int | None:
    for pat in PAGE_MARKER_PATTERNS:
        m = pat.match(line)
        if m:
            return int(m.group(1))
    return None


def is_structural_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if s.startswith("#"):  # heading
        return True
    if s.startswith("|") or re.match(r"^[:\-\s|]+$", s):  # table row / separator
        return True
    if s.startswith("<!--") and s.endswith("-->"):  # html comment
        return True
    if re.match(r"^(\*{3,}|-{3,}|_{3,})$", s):  # horizontal rule
        return True
    if s.startswith("![") and s.endswith(")"):  # standalone image
        return True
    return False


def anchor_markdown(text: str, paper_id: str, min_chars: int) -> tuple[str, int]:
    lines = text.splitlines()
    out_lines: list[str] = []
    in_fence = False
    in_math_block = False
    in_frontmatter = False
    current_page: int | None = None
    para_counter_by_page: dict[int | None, int] = {}
    # Reserve existing IDs before assigning new ones, even for text inserted
    # before a previously cited paragraph. Never renumber old citations.
    existing = re.compile(rf"\[{re.escape(paper_id)}(?:-p(\d+))?-s(\d+)\][ \t]*\r?$", re.I | re.M)
    for page, seq in existing.findall(text):
        key = int(page) if page else None
        para_counter_by_page[key] = max(int(seq), para_counter_by_page.get(key, 0))
    added_count = 0

    if lines and lines[0].strip() == "---":
        in_frontmatter = True

    para_buf: list[str] = []

    def flush_paragraph() -> None:
        nonlocal added_count
        if not para_buf:
            return
        joined_text = "\n".join(para_buf)
        stripped_len = len(re.sub(r"\s+", "", joined_text))
        if ANCHOR_SUFFIX_RE.search(para_buf[-1]) or stripped_len < min_chars:
            out_lines.extend(para_buf)
        else:
            idx = para_counter_by_page.get(current_page, 0) + 1
            para_counter_by_page[current_page] = idx
            if current_page is not None:
                tag = f"[{paper_id}-p{current_page}-s{idx}]"
            else:
                tag = f"[{paper_id}-s{idx}]"
            para_buf[-1] = f"{para_buf[-1].rstrip()} {tag}"
            out_lines.extend(para_buf)
            added_count += 1
        para_buf.clear()

    for i, line in enumerate(lines):
        stripped = line.strip()

        if in_frontmatter:
            out_lines.append(line)
            if i > 0 and stripped == "---":
                in_frontmatter = False
            continue

        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush_paragraph()
            in_fence = not in_fence
            out_lines.append(line)
            continue

        if in_fence:
            out_lines.append(line)
            continue

        if stripped == "$$":
            flush_paragraph()
            in_math_block = not in_math_block
            out_lines.append(line)
            continue

        if in_math_block:
            out_lines.append(line)
            continue

        page_num = detect_page_marker(line)
        if page_num is not None:
            flush_paragraph()
            current_page = page_num
            out_lines.append(line)
            continue

        if is_structural_line(line):
            flush_paragraph()
            out_lines.append(line)
            continue

        para_buf.append(line)

    flush_paragraph()
    result = "\n".join(out_lines) + ("\n" if text.endswith("\n") else "")
    return result, added_count


def ensure_meta_entry(meta_path: Path, paper_id: str, md_rel_path: str) -> bool:
    if meta_path.exists():
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        data = {"topic": meta_path.parent.name, "mode": "report", "papers": {}}
    papers = data.setdefault("papers", {})
    if paper_id in papers:
        return False
    papers[paper_id] = {
        "authors": "待补全",
        "short_author": "Unknown",
        "year": "",
        "title": f"待补全 ({paper_id})",
        "venue": "",
        "doi_or_url": "",
        "authority": "unrated",
        "md_file": md_rel_path,
    }
    meta_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="为 02_clean_md/ 下的文献自动注入可溯源锚点")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--file", help="仅处理单个指定 Markdown 文件（可选）")
    parser.add_argument("--min-chars", type=int, default=15, help="添加锚点的最小非空字符数（默认 15）")
    parser.add_argument("--pad", type=int, default=0, help="强制编号位数（如 3 表示 P001；0 表示保留文件名位数）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览统计，不写回文件")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    clean_dir = root / "02_clean_md"
    meta_path = root / "meta.json"

    if args.file:
        targets = [Path(args.file).resolve()]
    else:
        if not clean_dir.exists():
            print(f"ERROR: 未找到目录 {clean_dir}")
            return 1
        targets = sorted(clean_dir.glob("*.md"))

    if not targets:
        print(f"未找到待处理的 .md 文件：{clean_dir}")
        return 0

    total_added = 0
    for md_path in targets:
        paper_id = extract_paper_id(md_path.stem, pad=args.pad)
        if not paper_id:
            print(f"[skip] 文件名未以 Pxxx 开头，跳过：{md_path.name}")
            continue
        original = md_path.read_text(encoding="utf-8")
        anchored, count = anchor_markdown(original, paper_id, args.min_chars)
        total_added += count
        if not args.dry_run and count > 0:
            md_path.write_text(anchored, encoding="utf-8")
        meta_added = False
        if not args.dry_run:
            rel = md_path.relative_to(root).as_posix() if md_path.is_relative_to(root) else md_path.name
            meta_added = ensure_meta_entry(meta_path, paper_id, rel)
        print(
            f"[ok] {md_path.name} ({paper_id}): 新增锚点 {count} 处"
            + ("，已在 meta.json 建档" if meta_added else "")
            + (" [dry-run]" if args.dry_run else "")
        )

    print(f"完成：共处理 {len(targets)} 个文件，新增锚点 {total_added} 处。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
