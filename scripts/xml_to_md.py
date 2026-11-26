#!/usr/bin/env python3
"""Convert JATS XML (PMC / Europe PMC / Springer) and Elsevier Full-Text XML
into clean, low-token Markdown ready for 02_clean_md/ and add_anchors.py.

Strips XML markup noise, author affiliations, and reference lists (<ref-list>,
<ce:bibliography>), while preserving headings, body paragraphs, Markdown tables,
and figure captions.
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_inline_text(elem: ET.Element, skip_tags: set[str] | None = None) -> str:
    """Recursively collect clean inline text, collapsing whitespace."""
    skip = skip_tags or {"xref", "label", "cross-ref", "cross-refs", "sup"}
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        lname = local_name(node.tag)
        if lname in {"table-wrap", "table", "fig", "figure", "ref-list", "bibliography"}:
            return
        if lname in skip and lname in {"label"}:
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            cl = local_name(child.tag)
            if cl in {"italic", "i"}:
                inner = clean_ws("".join(child.itertext()))
                if inner:
                    parts.append(f"*{inner}*")
            elif cl in {"bold", "b"}:
                inner = clean_ws("".join(child.itertext()))
                if inner:
                    parts.append(f"**{inner}**")
            elif cl in {"table-wrap", "table", "fig", "figure"}:
                pass
            else:
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(elem)
    text = clean_ws("".join(parts))
    # Remove empty citation brackets left over if any
    text = re.sub(r"\[\s*\]", "", text)
    text = re.sub(r"\s+([,.;:?!])", r"\1", text)
    return text.strip()


def render_table_md(table_elem: ET.Element, caption: str = "") -> list[str]:
    """Convert a JATS/HTML/CALS table element into Markdown table lines."""
    rows: list[list[str]] = []
    for elem in table_elem.iter():
        lname = local_name(elem.tag)
        if lname in {"tr", "row"}:
            cells: list[str] = []
            for child in elem:
                cl = local_name(child.tag)
                if cl in {"th", "td", "entry"}:
                    cell_txt = clean_ws("".join(child.itertext())).replace("|", "\\|")
                    cells.append(cell_txt)
            if any(cells):
                rows.append(cells)

    if not rows:
        return []

    max_cols = max(len(r) for r in rows)
    norm_rows = [r + [""] * (max_cols - len(r)) for r in rows]

    out: list[str] = []
    if caption:
        out.append(f"**{caption}**")
        out.append("")
    out.append("| " + " | ".join(norm_rows[0]) + " |")
    out.append("| " + " | ".join(["---"] * max_cols) + " |")
    for r in norm_rows[1:]:
        out.append("| " + " | ".join(r) + " |")
    out.append("")
    return out


def convert_jats(root: ET.Element) -> str:
    lines: list[str] = []

    # Metadata
    title = ""
    journal = ""
    year = ""
    doi = ""
    pmid = ""
    authors: list[str] = []

    for elem in root.iter():
        lname = local_name(elem.tag)
        if lname == "article-title" and not title:
            title = clean_ws("".join(elem.itertext()))
        elif lname == "journal-title" and not journal:
            journal = clean_ws("".join(elem.itertext()))
        elif lname == "article-id":
            id_type = (elem.attrib.get("pub-id-type") or "").lower()
            if id_type == "doi" and not doi:
                doi = clean_ws(elem.text or "")
            elif id_type == "pmid" and not pmid:
                pmid = clean_ws(elem.text or "")
        elif lname == "pub-date" and not year:
            for ch in elem:
                if local_name(ch.tag) == "year" and ch.text:
                    year = clean_ws(ch.text)
                    break
        elif lname == "contrib" and elem.attrib.get("contrib-type", "author") == "author":
            surname = ""
            given = ""
            for ch in elem.iter():
                cl = local_name(ch.tag)
                if cl == "surname" and not surname:
                    surname = clean_ws(ch.text or "")
                elif cl == "given-names" and not given:
                    given = clean_ws(ch.text or "")
            if surname:
                authors.append(f"{surname} {given}".strip())

    lines.append(f"# {title or 'Untitled Paper'}")
    lines.append("")
    meta_parts = []
    if authors:
        a_str = ", ".join(authors[:6]) + (" et al." if len(authors) > 6 else "")
        meta_parts.append(f"**Authors**: {a_str}")
    if year:
        meta_parts.append(f"**Year**: {year}")
    if journal:
        meta_parts.append(f"**Journal**: {journal}")
    if doi:
        meta_parts.append(f"**DOI**: {doi}")
    if pmid:
        meta_parts.append(f"**PMID**: {pmid}")
    if meta_parts:
        lines.append("- " + " | ".join(meta_parts))
        lines.append("")

    # Abstract
    for elem in root.iter():
        if local_name(elem.tag) == "abstract":
            lines.append("## Abstract")
            lines.append("")
            for sub in elem:
                sl = local_name(sub.tag)
                if sl == "sec":
                    stitle = ""
                    for ch in sub:
                        if local_name(ch.tag) == "title":
                            stitle = clean_ws("".join(ch.itertext()))
                        elif local_name(ch.tag) == "p":
                            pt = extract_inline_text(ch)
                            if pt:
                                prefix = f"**{stitle}**: " if stitle else ""
                                lines.append(prefix + pt)
                                lines.append("")
                                stitle = ""
                elif sl == "p":
                    pt = extract_inline_text(sub)
                    if pt:
                        lines.append(pt)
                        lines.append("")
            break

    # Body sections
    def walk_sec(node: ET.Element, depth: int = 2) -> None:
        for ch in node:
            cl = local_name(ch.tag)
            if cl == "title":
                t = clean_ws("".join(ch.itertext()))
                if t:
                    hashes = "#" * min(depth, 5)
                    lines.append(f"{hashes} {t}")
                    lines.append("")
            elif cl == "p":
                pt = extract_inline_text(ch)
                if pt:
                    lines.append(pt)
                    lines.append("")
                for sub in ch:
                    scl = local_name(sub.tag)
                    if scl == "table-wrap":
                        cap = clean_ws(" ".join("".join(x.itertext()) for x in sub if local_name(x.tag) in {"label", "caption"}))
                        lines.extend(render_table_md(sub, cap))
                    elif scl == "fig":
                        cap = clean_ws(" ".join("".join(x.itertext()) for x in sub if local_name(x.tag) in {"label", "caption"}))
                        if cap:
                            lines.append(f"> **[Figure]** {cap}")
                            lines.append("")
            elif cl == "sec":
                walk_sec(ch, depth + 1)
            elif cl == "table-wrap":
                cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                lines.extend(render_table_md(ch, cap))
            elif cl == "fig":
                cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                if cap:
                    lines.append(f"> **[Figure]** {cap}")
                    lines.append("")
            elif cl == "list":
                for li in ch:
                    if local_name(li.tag) == "list-item":
                        lt = extract_inline_text(li)
                        if lt:
                            lines.append(f"- {lt}")
                lines.append("")

    body = None
    for elem in root.iter():
        if local_name(elem.tag) == "body":
            body = elem
            break
    if body is not None:
        walk_sec(body, depth=2)

    return "\n".join(lines).strip() + "\n"


def convert_elsevier(root: ET.Element) -> str:
    lines: list[str] = []
    title = ""
    journal = ""
    year = ""
    doi = ""
    abstract_text = ""
    authors: list[str] = []

    for elem in root.iter():
        lname = local_name(elem.tag)
        if lname == "title" and not title and elem.text:
            title = clean_ws(elem.text)
        elif lname == "publicationname" and not journal and elem.text:
            journal = clean_ws(elem.text)
        elif lname == "coverdate" and not year and elem.text:
            year = clean_ws(elem.text)[:4]
        elif lname == "doi" and not doi and elem.text:
            doi = clean_ws(elem.text)
        elif lname == "creator" and elem.text:
            authors.append(clean_ws(elem.text))
        elif lname == "description" and not abstract_text and elem.text:
            abstract_text = clean_ws(elem.text)

    lines.append(f"# {title or 'Untitled Paper'}")
    lines.append("")
    meta_parts = []
    if authors:
        a_str = ", ".join(authors[:6]) + (" et al." if len(authors) > 6 else "")
        meta_parts.append(f"**Authors**: {a_str}")
    if year:
        meta_parts.append(f"**Year**: {year}")
    if journal:
        meta_parts.append(f"**Journal**: {journal}")
    if doi:
        meta_parts.append(f"**DOI**: {doi}")
    if meta_parts:
        lines.append("- " + " | ".join(meta_parts))
        lines.append("")

    # Prefer structured ce:abstract if present, else coredata dc:description
    ce_abs_paras: list[str] = []
    for elem in root.iter():
        if local_name(elem.tag) == "abstract":
            for sub in elem.iter():
                if local_name(sub.tag) in {"simple-para", "para"}:
                    t = extract_inline_text(sub)
                    if t:
                        ce_abs_paras.append(t)
            if ce_abs_paras:
                break

    if ce_abs_paras or abstract_text:
        lines.append("## Abstract")
        lines.append("")
        if ce_abs_paras:
            for p in ce_abs_paras:
                lines.append(p)
                lines.append("")
        else:
            lines.append(abstract_text)
            lines.append("")

    # Walk ce:sections
    def walk_ce_section(node: ET.Element, depth: int = 2) -> None:
        for ch in node:
            cl = local_name(ch.tag)
            if cl == "section-title":
                t = clean_ws("".join(ch.itertext()))
                if t:
                    lines.append(f"{'#' * min(depth, 5)} {t}")
                    lines.append("")
            elif cl in {"para", "simple-para"}:
                pt = extract_inline_text(ch)
                if pt:
                    lines.append(pt)
                    lines.append("")
            elif cl == "section":
                walk_ce_section(ch, depth + 1)
            elif cl == "table":
                cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                lines.extend(render_table_md(ch, cap))
            elif cl == "figure":
                cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                if cap:
                    lines.append(f"> **[Figure]** {cap}")
                    lines.append("")
            elif cl == "list":
                for li in ch.iter():
                    if local_name(li.tag) == "list-item":
                        lt = extract_inline_text(li)
                        if lt:
                            lines.append(f"- {lt}")
                lines.append("")

    sections_found = False
    for elem in root.iter():
        if local_name(elem.tag) == "sections":
            sections_found = True
            walk_ce_section(elem, depth=2)

    # Floats (tables & figures outside sections)
    for elem in root.iter():
        if local_name(elem.tag) == "floats":
            for ch in elem:
                cl = local_name(ch.tag)
                if cl == "table":
                    cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                    lines.extend(render_table_md(ch, cap))
                elif cl == "figure":
                    cap = clean_ws(" ".join("".join(x.itertext()) for x in ch if local_name(x.tag) in {"label", "caption"}))
                    if cap:
                        lines.append(f"> **[Figure]** {cap}")
                        lines.append("")

    # Fallback: xocs:rawtext for older Elsevier articles without structured ce:sections
    if not sections_found:
        for elem in root.iter():
            if local_name(elem.tag) == "rawtext" and elem.text and len(elem.text.strip()) > 1000:
                lines.append("## Full Text (Extracted Raw Text)")
                lines.append("")
                for para in re.split(r"\n\s*\n+", elem.text.strip()):
                    p = clean_ws(para)
                    if p:
                        lines.append(p)
                        lines.append("")
                break

    return "\n".join(lines).strip() + "\n"


def convert_xml_file(xml_path: Path) -> str:
    raw = xml_path.read_bytes()
    root = ET.fromstring(raw)
    root_name = local_name(root.tag)
    if root_name == "full-text-retrieval-response" or any(
        local_name(e.tag) == "sections" and "elsevier" in e.tag.lower() for e in root.iter()
    ):
        return convert_elsevier(root)
    return convert_jats(root)


def main() -> int:
    parser = argparse.ArgumentParser(description="将 JATS XML / Elsevier XML 无损转换为干净的 Markdown")
    parser.add_argument("--file", help="单个 XML 文件路径")
    parser.add_argument("--output", help="单个输出 MD 文件路径（配合 --file）")
    parser.add_argument("--in-dir", help="批量输入 XML 目录")
    parser.add_argument("--out-dir", help="批量输出 MD 目录（如 02_clean_md）")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出 MD")
    args = parser.parse_args()

    if args.file:
        src = Path(args.file).resolve()
        dst = Path(args.output).resolve() if args.output else src.with_suffix(".md")
        md = convert_xml_file(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(md, encoding="utf-8")
        print(f"[ok] {src.name} -> {dst.name} ({len(md)} chars)")
        return 0

    if not args.in_dir or not args.out_dir:
        print("ERROR: 请提供 --file 或同时提供 --in-dir 与 --out-dir", file=sys.stderr)
        return 1

    in_dir = Path(args.in_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    xml_files = sorted(in_dir.rglob("*.xml"))
    ok_count = 0
    skip_count = 0
    fail_count = 0
    for xf in xml_files:
        dst = out_dir / f"{xf.stem}.md"
        if dst.exists() and not args.overwrite:
            skip_count += 1
            continue
        try:
            md = convert_xml_file(xf)
            if len(md) < 300:
                print(f"[warn] {xf.name}: 输出过短 ({len(md)} chars)，可能仅含摘要")
            dst.write_text(md, encoding="utf-8")
            ok_count += 1
        except Exception as e:
            fail_count += 1
            print(f"[fail] {xf.name}: {e}", file=sys.stderr)

    print(f"完成：转换 {ok_count}，跳过 {skip_count}，失败 {fail_count}（输出目录：{out_dir}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
