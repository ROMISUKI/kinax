#!/usr/bin/env python3
"""Convert JATS XML (PMC / Europe PMC / Springer) and Elsevier Full-Text XML
into clean, low-token Markdown ready for 02_clean_md/ and add_anchors.py.

Strips XML markup noise, author affiliations, and reference lists (<ref-list>,
<ce:bibliography>), while preserving headings, body paragraphs, Markdown tables,
and figure captions.
"""

from __future__ import annotations

import argparse
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) ResearchSynthesisBot/1.1"


def load_secret(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
                reg_val, _ = winreg.QueryValueEx(key, name)
                if isinstance(reg_val, str) and reg_val.strip():
                    return reg_val.strip()
        except OSError:
            pass
    env_file = Path.home() / ".config" / "research-keys.env"
    if env_file.exists():
        for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                cleaned = v.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned
    return ""


def _http_get_bytes(url: str, headers: dict[str, str] | None = None, timeout: int = 25) -> tuple[bytes | None, str]:
    hdrs = {"User-Agent": USER_AGENT}
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    for name, value in (headers or {}).items():
        req.add_unredirected_header(name, value)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = resp.read()
            ct = (resp.headers.get("Content-Type") or "").lower()
            return data, ct
    except Exception:
        return None, ""


def _is_image_bytes(data: bytes) -> str:
    """Return canonical extension if bytes look like a real raster image, else ''."""
    if not data or len(data) < 64:
        return ""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:2] == b"\xff\xd8":
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tif"
    return ""


class FigureFetcher:
    """Download original high-res figures for PMC JATS, Springer Nature OA JATS, and Elsevier XML."""

    def __init__(self, out_dir: Path, stem: str, *, enabled: bool = False) -> None:
        self.out_dir = out_dir
        self.stem = stem
        self.enabled = enabled
        self.img_dir = out_dir / "images" / stem
        self.seq = 0
        self.downloaded = 0
        self.skipped = 0
        self.failed = 0
        self._pmc_blobs: dict[str, str] | None = None
        self._elsevier_key: str | None = None

    def _ensure_pmc_blobs(self, pmcid: str) -> dict[str, str]:
        if self._pmc_blobs is not None:
            return self._pmc_blobs
        self._pmc_blobs = {}
        if not pmcid:
            return self._pmc_blobs
        pmc_norm = pmcid.upper() if pmcid.upper().startswith("PMC") else f"PMC{pmcid}"
        raw, _ = _http_get_bytes(f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_norm}/", timeout=25)
        if not raw:
            return self._pmc_blobs
        txt = raw.decode("utf-8", errors="replace")
        urls = set(re.findall(r'https://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^\s"\'<>]+', txt))
        for u in urls:
            fname = urllib.parse.unquote(u.rsplit("/", 1)[-1])
            low = fname.lower()
            self._pmc_blobs[low] = u
            stem_k = Path(low).stem
            # Prefer jpg/png over gif thumbnail when indexing by stem
            if stem_k not in self._pmc_blobs or (self._pmc_blobs[stem_k].lower().endswith(".gif") and not low.endswith(".gif")):
                self._pmc_blobs[stem_k] = u
        return self._pmc_blobs

    def _save_or_reuse(self, url: str, headers: dict[str, str] | None = None, preferred_ext: str = ".jpg") -> str:
        self.seq += 1
        base_name = f"fig_{self.seq:02d}"
        # Check if already downloaded under any image extension
        for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif"):
            existing = self.img_dir / f"{base_name}{ext}"
            if existing.exists() and existing.stat().st_size >= 64:
                self.skipped += 1
                return f"images/{self.stem}/{existing.name}"

        data, _ = _http_get_bytes(url, headers=headers, timeout=30)
        ext = _is_image_bytes(data) if data else ""
        if not ext:
            self.failed += 1
            return ""
        self.img_dir.mkdir(parents=True, exist_ok=True)
        dest = self.img_dir / f"{base_name}{ext or preferred_ext}"
        dest.write_bytes(data)
        self.downloaded += 1
        time.sleep(0.15)
        return f"images/{self.stem}/{dest.name}"

    def fetch_jats_fig(self, fig_elem: ET.Element, *, pmcid: str, doi: str) -> str:
        if not self.enabled:
            return ""
        hrefs: list[str] = []
        for ch in fig_elem.iter():
            if local_name(ch.tag) == "graphic":
                href = next((v.strip() for k, v in ch.attrib.items() if k.endswith("href") and v.strip()), "")
                if href:
                    hrefs.append(href)
        if not hrefs:
            return ""
        # Prefer high-res jpg/png over gif thumbnail
        hrefs.sort(key=lambda h: (1 if h.lower().endswith(".gif") else 0))
        href = hrefs[0]

        # Route 1: Springer Nature / BMC OA MediaObjects static high-res CDN
        if "mediaobjects/" in href.lower() and doi:
            enc_doi = urllib.parse.quote(doi, safe="")
            rel_href = href.lstrip("/")
            url = f"https://media.springernature.com/full/springer-static/image/art%3A{enc_doi}/{rel_href}"
            rel = self._save_or_reuse(url, preferred_ext=Path(href).suffix.lower() or ".png")
            if rel:
                return rel

        # Route 2: PMC CDN blobs resolved from article page
        if pmcid:
            blobs = self._ensure_pmc_blobs(pmcid)
            fname = Path(href).name.lower()
            stem_k = Path(fname).stem
            cand_url = blobs.get(fname) or blobs.get(stem_k)
            if cand_url:
                return self._save_or_reuse(cand_url, preferred_ext=Path(cand_url).suffix.lower() or ".jpg")
            self.failed += 1
            return ""

        self.failed += 1
        return ""

    def fetch_elsevier_fig(self, fig_elem: ET.Element, obj_map: dict[str, str]) -> str:
        if not self.enabled or not obj_map:
            return ""
        locator = ""
        for ch in fig_elem.iter():
            if local_name(ch.tag) == "link":
                loc = (ch.attrib.get("locator") or "").strip()
                if loc:
                    locator = loc
                    break
        if not locator:
            return ""
        url = obj_map.get(locator.lower())
        if not url:
            return ""
        if self._elsevier_key is None:
            self._elsevier_key = load_secret("ELSEVIER_API_KEY")
        if not self._elsevier_key:
            self.failed += 1
            return ""
        # Strip ?httpAccept=... query so Accept header works cleanly
        clean_url = url.split("?", 1)[0]
        return self._save_or_reuse(
            clean_url,
            headers={"X-ELS-APIKey": self._elsevier_key, "Accept": "image/jpeg, image/png, */*"},
            preferred_ext=".jpg",
        )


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


def convert_jats(root: ET.Element, fetcher: FigureFetcher | None = None) -> str:
    lines: list[str] = []

    # Metadata
    title = ""
    journal = ""
    year = ""
    doi = ""
    pmid = ""
    pmcid = ""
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
            elif id_type in {"pmc", "pmcid"} and not pmcid:
                pmcid = clean_ws(elem.text or "")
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
                        rel_img = fetcher.fetch_jats_fig(sub, pmcid=pmcid, doi=doi) if fetcher else ""
                        if rel_img:
                            alt = cap[:80] if cap else Path(rel_img).stem
                            lines.append(f"![{alt}]({rel_img})")
                            lines.append("")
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
                rel_img = fetcher.fetch_jats_fig(ch, pmcid=pmcid, doi=doi) if fetcher else ""
                if rel_img:
                    alt = cap[:80] if cap else Path(rel_img).stem
                    lines.append(f"![{alt}]({rel_img})")
                    lines.append("")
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


def _build_elsevier_object_map(root: ET.Element) -> dict[str, str]:
    """Map Elsevier figure locator (e.g. 'gr1') -> best available Object API URL (preferring _lrg.jpg)."""
    best: dict[str, tuple[int, str]] = {}
    for elem in root.iter():
        if local_name(elem.tag) != "object" or not elem.text:
            continue
        url = elem.text.strip()
        # Never send the API key to an arbitrary host named in the source XML.
        if not url.startswith("https://api.elsevier.com/content/object/"):
            continue
        ref = (elem.attrib.get("ref") or "").strip().lower()
        otype = (elem.attrib.get("type") or "").strip().upper()
        mime = (elem.attrib.get("mimetype") or "").strip().lower()
        if mime and not mime.startswith("image/"):
            continue
        if not ref:
            m = re.search(r"-([a-z]+\d+)(?:_lrg|_sml)?\.(?:jpg|jpeg|png|gif)", url, re.IGNORECASE)
            if m:
                ref = m.group(1).lower()
        if not ref:
            continue
        low_u = url.split("?", 1)[0].lower()
        score = 0
        if "_lrg." in low_u or otype == "IMAGE-HIGH-RES":
            score = 3
        elif otype == "IMAGE-DOWNSAMPLED" or (low_u.endswith((".jpg", ".jpeg", ".png")) and "_sml." not in low_u):
            score = 2
        elif low_u.endswith(".gif") or otype == "IMAGE-THUMBNAIL" or "_sml." in low_u:
            score = 1
        if score == 0:
            continue
        if ref not in best or score > best[ref][0]:
            best[ref] = (score, url)
    return {k: v[1] for k, v in best.items()}


def convert_elsevier(root: ET.Element, fetcher: FigureFetcher | None = None) -> str:
    lines: list[str] = []
    obj_map = _build_elsevier_object_map(root) if (fetcher and fetcher.enabled) else {}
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
                rel_img = fetcher.fetch_elsevier_fig(ch, obj_map) if fetcher else ""
                if rel_img:
                    alt = cap[:80] if cap else Path(rel_img).stem
                    lines.append(f"![{alt}]({rel_img})")
                    lines.append("")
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
                    rel_img = fetcher.fetch_elsevier_fig(ch, obj_map) if fetcher else ""
                    if rel_img:
                        alt = cap[:80] if cap else Path(rel_img).stem
                        lines.append(f"![{alt}]({rel_img})")
                        lines.append("")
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


def convert_xml_file(xml_path: Path, *, fetcher: FigureFetcher | None = None) -> str:
    raw = xml_path.read_bytes()
    root = ET.fromstring(raw)
    root_name = local_name(root.tag)
    if root_name == "full-text-retrieval-response" or any(
        local_name(e.tag) == "sections" and "elsevier" in e.tag.lower() for e in root.iter()
    ):
        return convert_elsevier(root, fetcher=fetcher)
    return convert_jats(root, fetcher=fetcher)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="将 JATS XML / Elsevier XML 无损转换为干净的 Markdown（可选拉取出版商高清原图）")
    parser.add_argument("--file", help="单个 XML 文件路径")
    parser.add_argument("--output", help="单个输出 MD 文件路径（配合 --file）")
    parser.add_argument("--in-dir", help="批量输入 XML 目录")
    parser.add_argument("--out-dir", help="批量输出 MD 目录（如 02_clean_md）")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出 MD")
    parser.add_argument(
        "--fetch-figures",
        action="store_true",
        help="自动顺着 XML <graphic>/<ce:figure> 标签下载 PMC / Springer Nature OA / Elsevier 高清原图至 <out-dir>/images/<stem>/ 并写入 MD 链接",
    )
    args = parser.parse_args()

    if args.file:
        src = Path(args.file).resolve()
        dst = Path(args.output).resolve() if args.output else src.with_suffix(".md")
        fetcher = FigureFetcher(dst.parent, dst.stem, enabled=True) if args.fetch_figures else None
        md = convert_xml_file(src, fetcher=fetcher)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(md, encoding="utf-8")
        fig_msg = (
            f" | 原图: 新下 {fetcher.downloaded}, 复用 {fetcher.skipped}, 失败 {fetcher.failed}"
            if fetcher
            else ""
        )
        print(f"[ok] {src.name} -> {dst.name} ({len(md)} chars){fig_msg}")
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
    fig_dl = 0
    fig_skip = 0
    fig_fail = 0
    for xf in xml_files:
        dst = out_dir / f"{xf.stem}.md"
        if dst.exists() and not args.overwrite:
            skip_count += 1
            continue
        try:
            fetcher = FigureFetcher(out_dir, xf.stem, enabled=True) if args.fetch_figures else None
            md = convert_xml_file(xf, fetcher=fetcher)
            if len(md) < 300:
                print(f"[warn] {xf.name}: 输出过短 ({len(md)} chars)，可能仅含摘要")
            dst.write_text(md, encoding="utf-8")
            ok_count += 1
            if fetcher:
                fig_dl += fetcher.downloaded
                fig_skip += fetcher.skipped
                fig_fail += fetcher.failed
                print(
                    f"[ok] {xf.name} -> {dst.name} | 原图: 新下 {fetcher.downloaded}, 复用 {fetcher.skipped}, 失败 {fetcher.failed}"
                )
        except Exception as e:
            fail_count += 1
            print(f"[fail] {xf.name}: {e}", file=sys.stderr)

    extra = f" | 原图合计: 新下 {fig_dl}, 复用 {fig_skip}, 失败 {fig_fail}" if args.fetch_figures else ""
    print(f"完成：转换 {ok_count}，跳过 {skip_count}，失败 {fail_count}{extra}（输出目录：{out_dir}）")
    return 1 if fail_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
