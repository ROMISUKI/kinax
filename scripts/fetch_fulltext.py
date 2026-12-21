#!/usr/bin/env python3
"""Standardized, legal full-text acquisition waterfall for research-synthesis.

Waterfall priority (XML preferred over PDF whenever available):
  0. Skip already downloaded valid files
  1. Europe PMC / PMC JATS XML (free, open, lossless structure)
  2. Elsevier ScienceDirect Full-Text API (requires ELSEVIER_API_KEY + institutional IP)
  3. Wiley TDM API (requires WILEY_TDM_TOKEN + institutional IP, rate-limited <= 3 req/s)
  4. Springer Nature Open Access / TDM API (optional SPRINGER_API_KEY)
  5. Unpaywall & OpenAlex OA PDF direct links (uses ACADEMIC_EMAIL / OPENALEX_API_KEY)

Security:
  - Reads credentials from process env, Windows HKCU\\Environment (no restart needed),
    or fallback ~/.config/research-keys.env.
  - NEVER prints secret values to stdout, stderr, or log files.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT_BASE = "ResearchSynthesisBot/1.0"

ELSEVIER_PREFIXES = ("10.1016/", "10.1053/", "10.1067/")
WILEY_PREFIXES = ("10.1111/", "10.1002/", "10.1046/", "10.1034/", "10.1113/", "10.1034/")
SPRINGER_PREFIXES = ("10.1007/", "10.1038/", "10.1186/", "10.1057/")


def load_secret(name: str) -> str:
    """Load credential safely from env -> Windows User registry -> ~/.config/research-keys.env."""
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


def normalize_doi(raw: str) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().rstrip(".")


def safe_slug(text: str, max_len: int = 48) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", text.strip())
    cleaned = cleaned.strip("._-")
    return cleaned[:max_len] or "paper"


def build_user_agent(email: str) -> str:
    if email:
        return f"{USER_AGENT_BASE} (mailto:{email})"
    return USER_AGENT_BASE


def http_get(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 35,
) -> tuple[int, dict[str, str], bytes, str]:
    """Perform HTTP GET returning (status_code, lowercased_headers, body, error_msg)."""
    req = urllib.request.Request(url, method="GET")
    for name, value in (headers or {}).items():
        if name.lower() in {"x-els-apikey", "wiley-tdm-client-token", "authorization"}:
            req.add_unredirected_header(name, value)
        else:
            req.add_header(name, value)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            status = getattr(resp, "status", 200)
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            data = resp.read()
            return status, resp_headers, data, ""
    except urllib.error.HTTPError as e:
        err_body = b""
        try:
            err_body = e.read()[:500]
        except Exception:
            pass
        resp_headers = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        # Response bodies can echo credentials; keep them out of persisted notes.
        return e.code, resp_headers, err_body, f"HTTP {e.code}"
    except Exception as e:
        return 0, {}, b"", type(e).__name__


def validate_pdf(data: bytes, min_bytes: int = 15000) -> tuple[bool, str]:
    if not data or len(data) < min_bytes:
        return False, f"too small ({len(data)} bytes)"
    if not data[:16].lstrip().startswith(b"%PDF"):
        return False, "not PDF header"
    try:
        import pymupdf

        doc = pymupdf.open(stream=data, filetype="pdf")
        pages = doc.page_count
        if pages < 1:
            doc.close()
            return False, "0 pages"
        p0 = doc[0]
        has_content = bool(p0.get_text("text").strip()) or bool(p0.get_images())
        doc.close()
        if not has_content:
            return False, "page 1 empty"
        return True, f"valid PDF ({pages}p, {len(data)}B)"
    except ImportError:
        return True, f"valid PDF header ({len(data)}B)"
    except Exception as e:
        return False, f"pymupdf error: {type(e).__name__}"


def validate_fulltext_xml(data: bytes) -> tuple[bool, str]:
    """Ensure XML is actual full text, not an abstract-only stub or error page."""
    if not data or len(data) < 4000:
        return False, f"XML too short ({len(data)} bytes)"
    text = data.decode("utf-8", errors="ignore")
    lower = text.lower()
    if "<html" in lower[:400] and "<article" not in lower[:800]:
        return False, "HTML page, not XML"
    # Check for JATS body or Elsevier full-text tags
    has_jats_body = "<body" in lower and ("<sec" in lower or "<p>" in lower or "<p " in lower)
    has_elsevier_body = (
        "<ce:sections" in lower
        or "<originaltext" in lower
        or "<xocs:rawtext" in lower
        or "<body" in lower
    )
    if has_jats_body or has_elsevier_body:
        # Extra check for Elsevier abstract-only responses that wrap metadata in <full-text-retrieval-response>
        if "<full-text-retrieval-response" in lower:
            has_real_sections = (
                "<ce:sections" in lower
                or ("<xocs:rawtext" in lower and len(text) > 12000)
                or ("<ce:para" in lower and text.lower().count("<ce:para") >= 5)
            )
            if not has_real_sections:
                return False, "Elsevier abstract-only stub (no institutional full-text body)"
        return True, f"valid full-text XML ({len(data)}B)"
    return False, "XML lacks full-text body tags (likely abstract-only)"


def try_europe_pmc(doi: str, pmid: str, pmcid: str, ua: str) -> tuple[bytes | None, str, str]:
    """Try Europe PMC JATS fullTextXML."""
    resolved_pmcid = pmcid.strip().upper() if pmcid else ""
    if resolved_pmcid and not resolved_pmcid.startswith("PMC"):
        resolved_pmcid = f"PMC{resolved_pmcid}"

    if not resolved_pmcid and (doi or pmid):
        q = f'DOI:"{doi}"' if doi else f"EXT_ID:{pmid} AND SRC:MED"
        search_url = (
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
            + urllib.parse.urlencode({"query": q, "format": "json", "resultType": "core", "pageSize": 3})
        )
        status, _, body, _ = http_get(search_url, {"User-Agent": ua}, timeout=20)
        if status == 200:
            try:
                js = json.loads(body.decode("utf-8", errors="ignore"))
                for rec in js.get("resultList", {}).get("result", []):
                    if rec.get("pmcid") and rec.get("isOpenAccess", "").upper() == "Y":
                        resolved_pmcid = rec["pmcid"]
                        break
                    if rec.get("pmcid") and not resolved_pmcid:
                        resolved_pmcid = rec["pmcid"]
            except Exception:
                pass

    if not resolved_pmcid:
        return None, "", "no PMCID"

    xml_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{resolved_pmcid}/fullTextXML"
    status, _, body, err = http_get(xml_url, {"User-Agent": ua, "Accept": "application/xml"}, timeout=30)
    if status == 200:
        ok, msg = validate_fulltext_xml(body)
        if ok:
            return body, "xml", f"EuropePMC({resolved_pmcid}): {msg}"
        return None, "", f"EuropePMC({resolved_pmcid}): {msg}"
    return None, "", f"EuropePMC({resolved_pmcid}): {err or status}"


def try_elsevier(doi: str, api_key: str, ua: str, prefer_xml: bool = True) -> tuple[bytes | None, str, str]:
    """Fetch full-text XML (fallback PDF) via Elsevier ScienceDirect Full-Text API."""
    if not api_key or not doi:
        return None, "", "missing key or doi"
    enc_doi = urllib.parse.quote(doi, safe="")
    base_url = f"https://api.elsevier.com/content/article/doi/{enc_doi}"
    notes: list[str] = []

    if prefer_xml:
        status, _, body, err = http_get(
            f"{base_url}?view=FULL",
            {
                "X-ELS-APIKey": api_key,
                "Accept": "text/xml",
                "User-Agent": ua,
            },
            timeout=35,
        )
        if status == 200:
            ok, msg = validate_fulltext_xml(body)
            if ok:
                return body, "xml", f"ElsevierAPI(XML): {msg}"
            notes.append(f"XML:{msg}")
        else:
            notes.append(f"XML:{err}")

    # Fallback: try PDF endpoint (useful for older scanned Elsevier articles without XML sections)
    status, _, body, err = http_get(
        base_url,
        {
            "X-ELS-APIKey": api_key,
            "Accept": "application/pdf",
            "User-Agent": ua,
        },
        timeout=45,
    )
    if status == 200:
        ok, msg = validate_pdf(body)
        if ok:
            return body, "pdf", f"ElsevierAPI(PDF): {msg}"
        notes.append(f"PDF:{msg}")
    else:
        notes.append(f"PDF:{err}")

    return None, "", "; ".join(notes)


def try_wiley(doi: str, token: str, ua: str) -> tuple[bytes | None, str, str]:
    """Fetch full-text PDF via Wiley TDM API (respects <= 3 req/s rate limit)."""
    if not token or not doi:
        return None, "", "missing token or doi"
    enc_doi = urllib.parse.quote(doi, safe="")
    url = f"https://api.wiley.com/onlinelibrary/tdm/v1/articles/{enc_doi}"
    status, _, body, err = http_get(
        url,
        {
            "Wiley-TDM-Client-Token": token,
            "Accept": "application/pdf",
            "User-Agent": ua,
        },
        timeout=50,
    )
    if status == 200:
        ok, msg = validate_pdf(body)
        if ok:
            return body, "pdf", f"WileyTDM(PDF): {msg}"
        return None, "", f"WileyTDM: {msg}"
    return None, "", f"WileyTDM: {err}"


def try_springer(doi: str, api_key: str, ua: str) -> tuple[bytes | None, str, str]:
    """Fetch JATS XML via Springer Nature Open Access API."""
    if not api_key or not doi:
        return None, "", "missing key or doi"
    url = "https://api.springernature.com/openaccess/jats?" + urllib.parse.urlencode(
        {"q": f"doi:{doi}", "api_key": api_key}
    )
    status, _, body, err = http_get(url, {"User-Agent": ua, "Accept": "application/xml"}, timeout=35)
    if status == 200:
        ok, msg = validate_fulltext_xml(body)
        if ok:
            return body, "xml", f"SpringerOA(XML): {msg}"
        return None, "", f"SpringerOA: {msg}"
    return None, "", f"SpringerOA: {err}"


def try_unpaywall_and_openalex(doi: str, email: str, oa_key: str, ua: str) -> tuple[bytes | None, str, str]:
    """Try legal OA PDF URLs from Unpaywall and OpenAlex."""
    candidate_urls: list[tuple[str, str]] = []
    notes: list[str] = []

    if email and doi:
        u_url = f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi, safe='')}?" + urllib.parse.urlencode(
            {"email": email}
        )
        status, _, body, err = http_get(u_url, {"User-Agent": ua}, timeout=20)
        if status == 200:
            try:
                js = json.loads(body.decode("utf-8", errors="ignore"))
                best = js.get("best_oa_location") or {}
                if best.get("url_for_pdf"):
                    candidate_urls.append(("Unpaywall", best["url_for_pdf"]))
                for loc in js.get("oa_locations") or []:
                    u = loc.get("url_for_pdf")
                    if u and all(u != existing for _, existing in candidate_urls):
                        candidate_urls.append(("Unpaywall", u))
            except Exception as e:
                notes.append(f"Unpaywall parse err: {e}")
        else:
            notes.append(f"Unpaywall:{err}")

    if doi:
        params = {}
        if oa_key:
            params["api_key"] = oa_key
        elif email:
            params["mailto"] = email
        oa_url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi, safe='')}"
        if params:
            oa_url += "?" + urllib.parse.urlencode(params)
        status, _, body, err = http_get(oa_url, {"User-Agent": ua}, timeout=20)
        if status == 200:
            try:
                js = json.loads(body.decode("utf-8", errors="ignore"))
                best = js.get("best_oa_location") or {}
                if best.get("pdf_url"):
                    u = best["pdf_url"]
                    if all(u != existing for _, existing in candidate_urls):
                        candidate_urls.append(("OpenAlex", u))
                oa_direct = (js.get("open_access") or {}).get("oa_url")
                if oa_direct and oa_direct.lower().endswith(".pdf"):
                    if all(oa_direct != existing for _, existing in candidate_urls):
                        candidate_urls.append(("OpenAlex", oa_direct))
            except Exception:
                pass

    for src, pdf_url in candidate_urls[:4]:
        status, _, body, err = http_get(pdf_url, {"User-Agent": ua, "Accept": "application/pdf"}, timeout=35)
        if status == 200:
            ok, msg = validate_pdf(body)
            if ok:
                return body, "pdf", f"{src}({urllib.parse.urlsplit(pdf_url).hostname}): {msg}"
            notes.append(f"{src}:{msg}")
        else:
            notes.append(f"{src}:{err}")

    return None, "", "; ".join(notes) if notes else "no OA PDF found"


def load_entries(input_path: Path) -> list[dict[str, str]]:
    """Load target papers from either meta.json or a CSV manifest."""
    entries: list[dict[str, str]] = []
    if input_path.suffix.lower() == ".json":
        data = json.loads(input_path.read_text(encoding="utf-8"))
        papers = data.get("papers", data)
        if isinstance(papers, dict):
            for pid, info in papers.items():
                if not isinstance(info, dict):
                    continue
                entries.append(
                    {
                        "id": str(pid),
                        "lang": str(info.get("lang") or ""),
                        "title": str(info.get("title") or ""),
                        "authors": str(info.get("authors") or ""),
                        "year": str(info.get("year") or ""),
                        "journal": str(info.get("venue") or info.get("journal") or ""),
                        "doi": normalize_doi(str(info.get("doi") or info.get("doi_or_url") or "")),
                        "pmid": str(info.get("pmid") or ""),
                        "pmcid": str(info.get("pmcid") or ""),
                        "authority": str(info.get("authority") or "unrated"),
                        "existing_file": str(info.get("raw_file") or ""),
                    }
                )
        return entries

    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        for idx, row in enumerate(csv.DictReader(f), start=1):
            pid = (row.get("id") or row.get("paper_id") or f"ROW{idx:03d}").strip()
            entries.append(
                {
                    "id": pid,
                    "lang": (row.get("lang") or "").strip(),
                    "title": (row.get("title") or "").strip(),
                    "authors": (row.get("authors") or "").strip(),
                    "year": (row.get("year") or "").strip(),
                    "journal": (row.get("journal") or row.get("venue") or "").strip(),
                    "doi": normalize_doi(row.get("doi") or row.get("DOI") or ""),
                    "pmid": (row.get("pmid") or row.get("PMID") or "").strip(),
                    "pmcid": (row.get("pmcid") or row.get("PMCID") or "").strip(),
                    "authority": (row.get("authority") or "unrated").strip(),
                    "existing_file": (row.get("existing_file") or row.get("raw_file") or "").strip(),
                }
            )
    return entries


def write_ris(path: Path, rows: list[dict[str, str]]) -> None:
    lines: list[str] = []
    for r in rows:
        lines.append("TY  - JOUR")
        if r.get("title"):
            lines.append(f"TI  - {r['title']}")
        if r.get("authors"):
            lines.append(f"AU  - {r['authors']}")
        if r.get("year"):
            lines.append(f"PY  - {r['year']}")
        if r.get("journal"):
            lines.append(f"JO  - {r['journal']}")
        if r.get("doi"):
            lines.append(f"DO  - {r['doi']}")
            lines.append(f"UR  - https://doi.org/{r['doi']}")
        if r.get("id"):
            lines.append(f"N1  - PaperID: {r['id']} | Reason: {r.get('reason', '')}")
        lines.append("ER  - ")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def build_paper_links(r: dict[str, str]) -> list[tuple[str, str]]:
    """Build clickable direct links (DOI / PubMed / Scholar / Wanfang / CNKI)."""
    links: list[tuple[str, str]] = []
    doi = normalize_doi(r.get("doi") or "")
    pmid = (r.get("pmid") or "").strip()
    title = (r.get("title") or "").strip()
    lang = (r.get("lang") or "").strip().upper()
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


def write_todo_md_and_html(prefix: Path, rows: list[dict[str, str]], title: str = "待人工/机构权限补全清单") -> None:
    """Write clickable Markdown (.md) and interactive one-click browser checklist (.html)."""
    import html as html_mod

    en_rows = [r for r in rows if not (r.get("lang", "").upper() == "ZH" or re.search(r"[\u4e00-\u9fff]", r.get("title", "")))]
    zh_rows = [r for r in rows if r not in en_rows]

    md_lines = [
        f"# {title}",
        "",
        f"共 **{len(rows)}** 篇待补（英文 **{len(en_rows)}** 篇，中文 **{len(zh_rows)}** 篇）。下载好的 PDF 请放入 `01_raw/manual_drop/`。",
        "",
        "> 提示：在 Markdown 编辑器里可直接点击（或 `Ctrl+点击`）链接；若编辑器默认进入编辑态，直接双击同目录的 **`"
        + prefix.with_suffix(".html").name
        + "`** 在 Chrome 里点一下即可打开并勾选进度。",
        "",
        "| ID | 年份 | 期刊 | 标题 | 直达链接 | 原因 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        links = build_paper_links(r)
        link_md = " · ".join(f"[{lbl}]({url})" for lbl, url in links) if links else "-"
        t = (r.get("title") or "").replace("|", "\\|")
        j = (r.get("journal") or "").replace("|", "\\|")[:36]
        rsn = (r.get("reason") or "").replace("|", "\\|")[:80]
        md_lines.append(f"| {r.get('id', '')} | {r.get('year', '')} | {j} | {t} | {link_md} | {rsn} |")

    md_lines.append("")
    md_lines.append("## 快捷链接列表（可点击）")
    md_lines.append("")
    for r in rows:
        links = build_paper_links(r)
        link_md = " | ".join(f"[{lbl}]({url})" for lbl, url in links) if links else "无链接"
        md_lines.append(f"- **{r.get('id', '')}**（{r.get('year', '')}）{r.get('title', '')} — {link_md}")

    prefix.with_suffix(".md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # Delegate HTML rendering to shared Skill template (assets/pending_checklist_template.html)
    script_dir = Path(__file__).resolve().parent
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))
    import render_checklist as rc  # noqa: E402

    rc.render_checklist_html(
        prefix.with_suffix(".html"),
        rows,
        title=title,
        storage_seed=str(prefix.parent),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="按官方 API / 开放获取瀑布流批量下载文献全文（XML 优先，次选 PDF）"
    )
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--input", help="输入清单（meta.json 或 CSV，默认 <topic_dir>/meta.json）")
    parser.add_argument("--out-dir", help="下载输出目录（默认 <topic_dir>/01_raw/papers）")
    parser.add_argument("--log", help="日志 CSV 输出路径（默认 <topic_dir>/01_raw/_archive/fetch_log.csv）")
    parser.add_argument("--todo-prefix", help="未命中清单输出前缀（默认生成 01_raw/待人工下载清单.html 及 _archive 下 .csv/.ris/.md）")
    parser.add_argument("--only-lang", help="仅处理指定语种，例如 EN")
    parser.add_argument("--limit", type=int, default=0, help="最多处理前 N 条（0 表示全部）")
    parser.add_argument("--delay", type=float, default=0.4, help="每次 API 请求间隔秒数（默认 0.4s，符合 Wiley <=3 req/s）")
    parser.add_argument("--update-meta", action="store_true", help="下载成功后同步写回 meta.json 的 raw_file 字段")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    input_path = Path(args.input).resolve() if args.input else (root / "meta.json")
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (root / "01_raw" / "papers")
    archive_dir = root / "01_raw" / "_archive"
    out_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    log_path = Path(args.log).resolve() if args.log else (archive_dir / "fetch_log.csv")

    elsevier_key = load_secret("ELSEVIER_API_KEY")
    wiley_token = load_secret("WILEY_TDM_TOKEN")
    springer_key = load_secret("SPRINGER_API_KEY")
    openalex_key = load_secret("OPENALEX_API_KEY")
    email = load_secret("ACADEMIC_EMAIL")
    ua = build_user_agent(email)

    print("Credential status (values hidden):")
    print(f"  ELSEVIER_API_KEY : {'SET' if elsevier_key else 'NOT_SET'}")
    print(f"  WILEY_TDM_TOKEN  : {'SET' if wiley_token else 'NOT_SET'}")
    print(f"  SPRINGER_API_KEY : {'SET' if springer_key else 'NOT_SET'}")
    print(f"  OPENALEX_API_KEY : {'SET' if openalex_key else 'NOT_SET'}")
    print(f"  ACADEMIC_EMAIL   : {'SET' if email else 'NOT_SET'}")

    entries = load_entries(input_path)
    if args.only_lang:
        want = args.only_lang.strip().lower()
        entries = [e for e in entries if e.get("lang", "").strip().lower() == want]
    if args.limit > 0:
        entries = entries[: args.limit]

    print(f"Loaded {len(entries)} entries from {input_path.name}; saving to {out_dir}")

    log_rows: list[dict[str, Any]] = []
    todo_rows: list[dict[str, str]] = []
    downloaded_map: dict[str, str] = {}
    counts = {"downloaded_xml": 0, "downloaded_pdf": 0, "exists": 0, "manual_todo": 0}

    for i, item in enumerate(entries, start=1):
        pid = item["id"]
        doi = item["doi"]
        pmid = item["pmid"]
        pmcid = item["pmcid"]
        slug = safe_slug(doi if doi else item["title"])

        # Check if already downloaded in out_dir
        existing_xml = out_dir / f"{pid}_{slug}.xml"
        existing_pdf = out_dir / f"{pid}_{slug}.pdf"
        if existing_xml.exists() and existing_xml.stat().st_size >= 4000:
            counts["exists"] += 1
            rel = existing_xml.relative_to(root).as_posix() if existing_xml.is_relative_to(root) else str(existing_xml)
            downloaded_map[pid] = rel
            log_rows.append(
                {
                    "id": pid,
                    "doi": doi,
                    "pmid": pmid,
                    "status": "exists",
                    "format": "xml",
                    "source": "local",
                    "file": rel,
                    "bytes": existing_xml.stat().st_size,
                    "detail": "already present",
                }
            )
            continue
        if existing_pdf.exists() and existing_pdf.stat().st_size >= 15000:
            counts["exists"] += 1
            rel = existing_pdf.relative_to(root).as_posix() if existing_pdf.is_relative_to(root) else str(existing_pdf)
            downloaded_map[pid] = rel
            log_rows.append(
                {
                    "id": pid,
                    "doi": doi,
                    "pmid": pmid,
                    "status": "exists",
                    "format": "pdf",
                    "source": "local",
                    "file": rel,
                    "bytes": existing_pdf.stat().st_size,
                    "detail": "already present",
                }
            )
            continue

        # Waterfall execution
        content: bytes | None = None
        fmt = ""
        source_detail = ""
        attempt_notes: list[str] = []
        doi_low = doi.lower()

        # 1. Europe PMC / PMC JATS XML
        if doi or pmid or pmcid:
            content, fmt, note = try_europe_pmc(doi, pmid, pmcid, ua)
            if content:
                source_detail = note
            else:
                attempt_notes.append(note)

        # 2. Elsevier ScienceDirect Full-Text API
        if not content and doi_low.startswith(ELSEVIER_PREFIXES) and elsevier_key:
            time.sleep(args.delay)
            content, fmt, note = try_elsevier(doi, elsevier_key, ua, prefer_xml=True)
            if content:
                source_detail = note
            else:
                attempt_notes.append(note)

        # 3. Wiley TDM API
        if not content and doi_low.startswith(WILEY_PREFIXES) and wiley_token:
            time.sleep(max(args.delay, 0.38))  # strictly <= 3 req/s
            content, fmt, note = try_wiley(doi, wiley_token, ua)
            if content:
                source_detail = note
            else:
                attempt_notes.append(note)

        # 4. Springer Nature OA API
        if not content and doi_low.startswith(SPRINGER_PREFIXES) and springer_key:
            time.sleep(args.delay)
            content, fmt, note = try_springer(doi, springer_key, ua)
            if content:
                source_detail = note
            else:
                attempt_notes.append(note)

        # 5. Unpaywall + OpenAlex OA
        if not content and doi:
            time.sleep(0.2)
            content, fmt, note = try_unpaywall_and_openalex(doi, email, openalex_key, ua)
            if content:
                source_detail = note
            else:
                attempt_notes.append(note)

        if content and fmt:
            target = out_dir / f"{pid}_{slug}.{fmt}"
            target.write_bytes(content)
            rel = target.relative_to(root).as_posix() if target.is_relative_to(root) else str(target)
            downloaded_map[pid] = rel
            counts[f"downloaded_{fmt}"] += 1
            print(f"[{i}/{len(entries)}] OK  {pid} ({fmt.upper()}) <- {source_detail}", flush=True)
            log_rows.append(
                {
                    "id": pid,
                    "doi": doi,
                    "pmid": pmid,
                    "status": "downloaded",
                    "format": fmt,
                    "source": source_detail.split(":")[0],
                    "file": rel,
                    "bytes": len(content),
                    "detail": source_detail,
                }
            )
        else:
            counts["manual_todo"] += 1
            reason = " | ".join(n for n in attempt_notes if n) or "no DOI/PMID or unentitled"
            print(f"[{i}/{len(entries)}] MISS {pid} ({doi or item['title'][:36]}) -> {reason[:120]}", flush=True)
            log_rows.append(
                {
                    "id": pid,
                    "doi": doi,
                    "pmid": pmid,
                    "status": "manual_todo",
                    "format": "",
                    "source": "",
                    "file": "",
                    "bytes": 0,
                    "detail": reason,
                }
            )
            todo_row = dict(item)
            todo_row["reason"] = reason
            todo_rows.append(todo_row)

    with log_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["id", "doi", "pmid", "status", "format", "source", "file", "bytes", "detail"],
        )
        writer.writeheader()
        writer.writerows(log_rows)

    todo_prefix = Path(args.todo_prefix).resolve() if args.todo_prefix else (archive_dir / "manual_todo")
    todo_csv = todo_prefix.with_suffix(".csv")
    todo_ris = todo_prefix.with_suffix(".ris")
    with todo_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["id", "lang", "year", "journal", "title", "authors", "doi", "pmid", "pmcid", "reason"],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(todo_rows)
    write_ris(todo_ris, todo_rows)
    write_todo_md_and_html(todo_prefix, todo_rows)
    # Keep a clean one-click 待人工下载清单.html right at 01_raw/ root
    if not args.todo_prefix:
        import shutil

        shutil.copy2(todo_prefix.with_suffix(".html"), root / "01_raw" / "待人工下载清单.html")

    if args.update_meta and (root / "meta.json").exists() and downloaded_map:
        meta_path = root / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        papers = meta.get("papers", {})
        updated = 0
        for pid, rel in downloaded_map.items():
            if pid in papers and isinstance(papers[pid], dict):
                papers[pid]["raw_file"] = rel
                papers[pid]["fulltext_status"] = "available"
                updated += 1
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Updated meta.json for {updated} papers.")

    print("\nSummary:")
    print(f"  Downloaded XML : {counts['downloaded_xml']}")
    print(f"  Downloaded PDF : {counts['downloaded_pdf']}")
    print(f"  Already exists : {counts['exists']}")
    print(f"  Manual todo    : {counts['manual_todo']}")
    print(f"  Log file       : {log_path}")
    print(f"  Manual todo    : {todo_csv}, {todo_ris}, {todo_prefix.with_suffix('.md')}, {todo_prefix.with_suffix('.html')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
