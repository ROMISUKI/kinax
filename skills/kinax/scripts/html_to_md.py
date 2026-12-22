#!/usr/bin/env python3
"""Convert academic full-text HTML (PMC, publisher HTML, Chinese medical journals)
into clean, low-token Markdown ready for 02_clean_md/ and add_anchors.py.

Features:
- Auto-detects UTF-8 / GB18030 (GBK/GB2312) encoding from BOM and <meta charset>.
- Rejects paywall, Cloudflare/anti-bot, login-redirect, or too-short stub pages.
- Strips navigation, headers, footers, scripts/styles, sidebars, and reference lists.
- Preserves headings, paragraphs, lists, figure captions, Markdown tables, and
  converts Chinese/English page markers into <!-- page: N --> for add_anchors.py.
- By default skips files whose target .md already exists (preserving XML > HTML priority).
"""

from __future__ import annotations

import argparse
import html as html_lib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

SKIP_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "button",
    "select",
    "option",
    "input",
    "textarea",
    "menu",
    "template",
    "canvas",
}

SKIP_ATTR_RE = re.compile(
    r"(?:^|[\s_-])(?:"
    r"ref-?list|references?|biblio(?:graphy)?|"
    r"usa-banner|usa-in-page-nav|ncbi-footer|pmc-permalink|"
    r"article_service_menu|qipao-content|search-content|"
    r"sidebar|breadcrumb|cookie|modal|dropdown|share-?bar|"
    r"citation-text|related-articles|page-nav|top-?nav|foot(?:er)?-?nav|"
    r"advertisement|advert|social-?share|login-?box|paywall"
    r")(?:$|[\s_-])",
    re.IGNORECASE,
)

REF_HEADING_RE = re.compile(
    r"^(?:\d+\.?\s*)?(?:references?|bibliography|参考文献|主要参考文献)\s*$",
    re.IGNORECASE,
)

PAGE_LINE_PATTERNS = (
    re.compile(r"^[\s\-—–|]*第\s*(\d+)\s*页[\s\-—–|]*$"),
    re.compile(r"^[\s\-—–|]*page\s*[:#]?\s*(\d+)[\s\-—–|]*$", re.IGNORECASE),
)

BAD_PAGE_SIGNATURES = (
    "just a moment...",
    "enable javascript and cookies to continue",
    "attention required! | cloudflare",
    "checking your browser before accessing",
    "access denied",
    "403 forbidden",
    "verify you are human",
    "验证您是真人",
    "安全验证",
    "请先登录",
    "机构登录",
)

BAD_TITLE_VALUES = {"lock", "pmc", "home", "document", "untitled", ""}


def decode_html_bytes(raw: bytes) -> tuple[str, str]:
    """Decode raw HTML bytes safely (supports UTF-8, UTF-16, and GBK/GB18030)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace"), "utf-16"

    head_ascii = raw[:4096].decode("latin-1", errors="ignore")
    m = re.search(r'charset\s*=\s*["\']?\s*([a-zA-Z0-9._-]+)', head_ascii, re.IGNORECASE)
    declared = m.group(1).lower() if m else ""
    if declared in {"gbk", "gb2312", "gb-2312", "gb18030"}:
        candidates = ("gb18030", "utf-8")
    elif declared in {"utf-8", "utf8"}:
        candidates = ("utf-8", "gb18030")
    else:
        candidates = ("utf-8", "gb18030")

    for enc in candidates:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def clean_ws(text: str) -> str:
    text = html_lib.unescape(text or "")
    text = text.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def detect_page_number(text: str) -> int | None:
    s = text.strip()
    if len(s) > 30:
        return None
    for pat in PAGE_LINE_PATTERNS:
        m = pat.match(s)
        if m:
            return int(m.group(1))
    return None


def extract_preferred_subtree(html_text: str) -> tuple[str, str]:
    """Extract document <title> and optionally narrow to <article> or <main> if rich enough."""
    title = ""
    tm = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.IGNORECASE | re.DOTALL)
    if tm:
        cand = clean_ws(re.sub(r"<[^>]+>", " ", tm.group(1)))
        # Strip trailing site suffix like " - PMC"
        cand = re.sub(r"\s*[-–|]\s*(?:PMC|PubMed Central)\s*$", "", cand, flags=re.IGNORECASE)
        if cand.lower() not in BAD_TITLE_VALUES:
            title = cand

    # Measure total rough text to make sure narrowing doesn't discard body content
    rough_full = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text, flags=re.IGNORECASE | re.DOTALL)
    rough_full = clean_ws(re.sub(r"<[^>]+>", " ", rough_full))
    full_len = max(len(rough_full), 1)

    for tag in ("article", "main"):
        matches = re.findall(rf"<{tag}\b[^>]*>.*?</{tag}>", html_text, re.IGNORECASE | re.DOTALL)
        if not matches:
            continue
        combined = "\n".join(matches)
        rough_sub = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", combined, flags=re.IGNORECASE | re.DOTALL)
        rough_sub = clean_ws(re.sub(r"<[^>]+>", " ", rough_sub))
        if len(rough_sub) >= 1500 and (len(rough_sub) / full_len) >= 0.35:
            return title, combined

    return title, html_text


class ArticleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.h1_seen = False
        self.stopped_at_refs = False

        self._skip_depth = 0
        self._buf: list[str] = []
        self._block_tag: str | None = None
        self._in_figcaption = False
        self._in_li = False

        # Table state
        self._in_table = False
        self._table_rows: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None

    def _should_skip_element(self, tag: str, attrs_dict: dict[str, str]) -> bool:
        if tag in SKIP_TAGS:
            return True
        if attrs_dict.get("hidden") is not None:
            return True
        style = (attrs_dict.get("style") or "").replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            return True
        for key in ("id", "class", "role", "aria-label"):
            val = attrs_dict.get(key) or ""
            if key == "role" and val.lower() in {"navigation", "banner", "contentinfo", "complementary", "search"}:
                return True
            if val and SKIP_ATTR_RE.search(val):
                return True
        return False

    def _flush_buf(self) -> None:
        if not self._buf:
            return
        text = clean_ws("".join(self._buf))
        self._buf.clear()
        if not text:
            return

        # Skip pure reference-list anchor noise or stop if references section begins
        if REF_HEADING_RE.match(text):
            self.stopped_at_refs = True
            return

        page_num = detect_page_number(text)
        if page_num is not None:
            self.blocks.append(f"<!-- page: {page_num} -->")
            return

        # Split inline Chinese page markers embedded in paragraph starts, e.g. "第 2 页 正文..."
        m_page = re.match(r"^第\s*(\d+)\s*页\s+(.+)$", text)
        if m_page:
            self.blocks.append(f"<!-- page: {m_page.group(1)} -->")
            text = m_page.group(2).strip()

        tag = self._block_tag
        if tag in {"h1", "h2", "h3", "h4"}:
            level = int(tag[1])
            if level == 1:
                self.h1_seen = True
            self.blocks.append(f"{'#' * level} {text}")
        elif self._in_figcaption:
            self.blocks.append(f"> **Figure / Caption**: {text}")
        elif self._in_li:
            self.blocks.append(f"- {text}")
        else:
            self.blocks.append(text)

    def _flush_table(self) -> None:
        if not self._table_rows:
            return
        max_cols = max(len(r) for r in self._table_rows)
        if max_cols == 0:
            self._table_rows.clear()
            return
        norm_rows = [r + [""] * (max_cols - len(r)) for r in self._table_rows]
        lines = [
            "| " + " | ".join(norm_rows[0]) + " |",
            "| " + " | ".join(":---" for _ in range(max_cols)) + " |",
        ]
        for row in norm_rows[1:]:
            lines.append("| " + " | ".join(row) + " |")
        self.blocks.append("\n".join(lines))
        self._table_rows.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if self.stopped_at_refs:
            return
        if self._skip_depth > 0:
            if tag not in {"br", "hr", "img", "meta", "link", "input"}:
                self._skip_depth += 1
            return

        attrs_dict = {k.lower(): (v or "") for k, v in attrs}
        if self._should_skip_element(tag, attrs_dict):
            if tag not in {"br", "hr", "img", "meta", "link", "input"}:
                self._skip_depth = 1
            return

        if tag == "table":
            self._flush_buf()
            self._in_table = True
            self._table_rows = []
            return
        if self._in_table:
            if tag == "tr":
                self._cur_row = []
            elif tag in {"th", "td"}:
                self._cur_cell = []
            elif tag == "br" and self._cur_cell is not None:
                self._cur_cell.append(" ")
            return

        if tag in {"h1", "h2", "h3", "h4"}:
            self._flush_buf()
            self._block_tag = tag
        elif tag == "figcaption":
            self._flush_buf()
            self._in_figcaption = True
            self._block_tag = "figcaption"
        elif tag == "li":
            self._flush_buf()
            self._in_li = True
            self._block_tag = "li"
        elif tag in {"p", "div", "section", "blockquote", "dt", "dd"}:
            self._flush_buf()
            self._block_tag = "p"
        elif tag == "br":
            self._buf.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.stopped_at_refs:
            return
        if self._skip_depth > 0:
            if tag not in {"br", "hr", "img", "meta", "link", "input"}:
                self._skip_depth = max(0, self._skip_depth - 1)
            return

        if self._in_table:
            if tag in {"th", "td"} and self._cur_cell is not None:
                cell_txt = clean_ws("".join(self._cur_cell)).replace("|", "\\|")
                if self._cur_row is not None:
                    self._cur_row.append(cell_txt)
                self._cur_cell = None
            elif tag == "tr" and self._cur_row is not None:
                if any(c for c in self._cur_row):
                    self._table_rows.append(self._cur_row)
                self._cur_row = None
            elif tag == "table":
                self._flush_table()
                self._in_table = False
            return

        if tag in {"h1", "h2", "h3", "h4"}:
            self._flush_buf()
            self._block_tag = None
        elif tag == "figcaption":
            self._flush_buf()
            self._in_figcaption = False
            self._block_tag = None
        elif tag == "li":
            self._flush_buf()
            self._in_li = False
            self._block_tag = None
        elif tag in {"p", "div", "section", "blockquote", "dt", "dd"}:
            self._flush_buf()
            self._block_tag = None

    def handle_data(self, data: str) -> None:
        if self.stopped_at_refs or self._skip_depth > 0:
            return
        if self._in_table:
            if self._cur_cell is not None:
                self._cur_cell.append(data)
            return
        if data:
            self._buf.append(data)

    def finish(self) -> list[str]:
        if self._in_table:
            self._flush_table()
        self._flush_buf()
        return self.blocks


def deduplicate_adjacent(blocks: list[str]) -> list[str]:
    out: list[str] = []
    for b in blocks:
        if out and out[-1] == b:
            continue
        out.append(b)
    return out


def convert_html_to_md(raw_bytes: bytes, min_chars: int) -> tuple[str, dict]:
    html_text, encoding = decode_html_bytes(raw_bytes)
    title, body_html = extract_preferred_subtree(html_text)

    parser = ArticleHTMLParser()
    parser.feed(body_html)
    parser.close()
    blocks = deduplicate_adjacent(parser.finish())

    if title and not parser.h1_seen:
        # Avoid repeating title if the very first block already equals the title
        if not blocks or blocks[0].strip() != title:
            blocks.insert(0, f"# {title}")
        else:
            blocks[0] = f"# {title}"

    md_text = "\n\n".join(blocks).strip() + "\n"
    plain_len = len(re.sub(r"\s+", "", md_text))

    lower_sample = md_text[:4000].lower()
    matched_bad = [sig for sig in BAD_PAGE_SIGNATURES if sig in lower_sample]
    is_bad = bool(matched_bad and plain_len < 3000) or plain_len < min_chars

    meta = {
        "encoding": encoding,
        "blocks": len(blocks),
        "plain_chars": plain_len,
        "stopped_at_refs": parser.stopped_at_refs,
        "rejected": is_bad,
        "reject_reason": (
            f"命中拦截页特征 ({', '.join(matched_bad)})"
            if (matched_bad and plain_len < 3000)
            else (f"有效正文过短 ({plain_len} < {min_chars} 字符，疑似摘要页或错误页)" if plain_len < min_chars else "")
        ),
    }
    return md_text, meta


def process_one(src: Path, dst: Path, overwrite: bool, min_chars: int) -> str:
    if dst.exists() and not overwrite:
        print(f"[skip] 已存在，保留原文件（XML>HTML 优先）：{dst.name}")
        return "skipped"

    raw_bytes = src.read_bytes()
    md_text, info = convert_html_to_md(raw_bytes, min_chars=min_chars)
    if info["rejected"]:
        print(f"[REJECT] {src.name} -> {info['reject_reason']}", file=sys.stderr)
        return "rejected"

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(md_text, encoding="utf-8")
    print(
        f"[ok] {src.name} -> {dst.name} "
        f"(enc={info['encoding']}, chars={info['plain_chars']}, blocks={info['blocks']}"
        + (", refs_stripped" if info["stopped_at_refs"] else "")
        + ")"
    )
    return "ok"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="将学术全文 HTML（PMC / 期刊网页 / GBK 中文医学期刊）无损清洗为干净 Markdown"
    )
    parser.add_argument("--file", help="单个 HTML 文件路径")
    parser.add_argument("--output", help="单个输出 MD 路径（配合 --file）")
    parser.add_argument("--in-dir", help="批量输入目录（如 01_raw/papers）")
    parser.add_argument("--out-dir", help="批量输出目录（如 02_clean_md）")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出 MD")
    parser.add_argument("--min-chars", type=int, default=1200, help="有效全文最小非空字符数（默认 1200）")
    args = parser.parse_args()

    if args.file:
        src = Path(args.file).resolve()
        if not src.exists():
            print(f"ERROR: 文件不存在：{src}", file=sys.stderr)
            return 1
        dst = Path(args.output).resolve() if args.output else src.with_suffix(".md")
        status = process_one(src, dst, args.overwrite, args.min_chars)
        return 0 if status in {"ok", "skipped"} else 2

    if args.in_dir:
        in_dir = Path(args.in_dir).resolve()
        out_dir = Path(args.out_dir).resolve() if args.out_dir else in_dir
        if not in_dir.exists():
            print(f"ERROR: 目录不存在：{in_dir}", file=sys.stderr)
            return 1
        targets = sorted(
            p for p in in_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".html", ".htm"}
        )
        if not targets:
            print(f"未找到 HTML 文件：{in_dir}")
            return 0
        counts = {"ok": 0, "skipped": 0, "rejected": 0}
        for src in targets:
            dst = out_dir / f"{src.stem}.md"
            st = process_one(src, dst, args.overwrite, args.min_chars)
            counts[st] += 1
        print(
            f"完成：成功 {counts['ok']}，跳过 {counts['skipped']}，拦截 {counts['rejected']}。"
        )
        return 0 if counts["rejected"] == 0 else 2

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
