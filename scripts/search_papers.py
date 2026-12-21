#!/usr/bin/env python3
"""Automated Stage 1a literature discovery, CNKI/Wanfang import, recall check, and citation snowballing.

Subcommands:
  venues       Discover top authoritative journals, authors, institutions, and landmark seeds via OpenAlex.
  search       Multi-source search (Europe PMC + OpenAlex) with rule pre-filtering & smart dedup -> CSV.
  import-cn    Import CNKI/Wanfang batch exports (.ris / .txt / .enw / .csv) into standard candidates CSV.
  check-recall Verify whether sentinel/landmark papers are recalled by candidates CSV.
  snowball     Backward co-citation + dual-track forward citations + bibliographic coupling from meta.json -> CSV.

Pure Python 3.10+ standard library only. Never prints API secrets.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

USER_AGENT = "ResearchSynthesisSearch/1.1"
OPENALEX_BASE = "https://api.openalex.org"
EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

CSV_FIELDS = [
    "title",
    "authors",
    "year",
    "venue",
    "doi",
    "pmid",
    "pmcid",
    "openalex_id",
    "lang",
    "citations",
    "is_oa",
    "pub_type",
    "is_preprint",
    "is_retracted",
    "authority",
    "track",
    "snowball_dir",
    "co_cited_count",
    "coupling_count",
    "source_url",
    "abstract",
]

NOISE_PUB_TYPES = {
    "erratum",
    "published erratum",
    "correction",
    "corrigendum",
    "retraction",
    "retraction of publication",
    "retracted publication",
    "retraction notice",
    "paratext",
    "letter",
    "comment",
    "editorial",
    "news",
    "biography",
    "book-review",
    "book review",
    "expression of concern",
}

PREPRINT_VENUES = (
    "arxiv",
    "biorxiv",
    "medrxiv",
    "chemrxiv",
    "ssrn",
    "research square",
    "preprints.org",
    "osf preprints",
    "chinaxiv",
)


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


def normalize_doi(raw: str) -> str:
    if not raw:
        return ""
    s = raw.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().lower().rstrip(".,;)")


def normalize_title(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", raw.lower())


def extract_title_numbers(raw: str) -> list[str]:
    """Extract numeric/roman-part tokens to avoid falsely merging Part I vs Part II or 1-year vs 5-year."""
    s = (raw or "").lower()
    nums = re.findall(r"\d+", s)
    romans = re.findall(r"\b(?:part|study|phase|stage|report)\s*(i{1,3}|iv|v|vi{0,3}|[1-9])\b", s)
    return nums + romans


def first_author_token(authors: str) -> str:
    if not authors:
        return ""
    first = re.split(r"[;,；，]", authors.strip())[0].strip().lower()
    if re.search(r"[\u4e00-\u9fff]", first):
        return re.sub(r"[^\u4e00-\u9fff]", "", first)
    parts = [p for p in re.split(r"[\s.]+", first) if p]
    return parts[-1] if parts else ""


def safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(str(val).strip())
    except (ValueError, TypeError):
        return default


def detect_lang(title: str, raw_lang: str = "") -> str:
    rl = (raw_lang or "").strip().lower()
    if rl in {"zh", "chi", "zho", "cn", "chinese", "中文"}:
        return "zh"
    if rl in {"en", "eng", "english", "英文"}:
        return "en"
    if re.search(r"[\u4e00-\u9fff]", title or ""):
        return "zh"
    return "en"


def has_valid_abstract(row: dict[str, Any]) -> bool:
    abs_txt = str(row.get("abstract") or "").strip()
    if not abs_txt:
        return False
    if str(row.get("lang") or "") == "zh" or re.search(r"[\u4e00-\u9fff]", abs_txt):
        return len(abs_txt) >= 20
    return len(abs_txt) >= 40


def detect_preprint(pub_type: str, venue: str, source_code: str = "") -> str:
    pt = (pub_type or "").lower()
    v = (venue or "").lower()
    sc = (source_code or "").upper()
    if sc == "PPR" or "preprint" in pt or "posted-content" in pt:
        return "Y"
    if any(pv in v for pv in PREPRINT_VENUES):
        return "Y"
    return "N"


def detect_retracted(pub_type: str, title: str, explicit_flag: Any = False) -> str:
    if explicit_flag in (True, "Y", "y", "true", "True", "1", 1):
        return "Y"
    pt = (pub_type or "").lower()
    t = (title or "").lower()
    if "retracted" in pt or "retraction of" in pt or "retraction notice" in pt:
        return "Y"
    if t.startswith("retracted:") or t.startswith("retraction:") or "撤稿声明" in t or t.startswith("【撤稿】"):
        return "Y"
    return "N"


def is_noise_pub_type(pub_type: str, title: str = "") -> str:
    """Return matched noise type reason, or empty string if clean."""
    tokens = [tok.strip().lower() for tok in re.split(r"[;,/|]", pub_type or "") if tok.strip()]
    for tok in tokens:
        if tok in NOISE_PUB_TYPES:
            return tok
    t = (title or "").strip().lower()
    for prefix in ("erratum:", "corrigendum:", "correction:", "letter to the editor", "reply to ", "comment on "):
        if t.startswith(prefix):
            return prefix.rstrip(": ")
    return ""


def apply_rule_prefilter(
    rows: list[dict[str, Any]],
    *,
    keep_noise: bool = False,
    exclude_preprints: bool = False,
    keep_retracted: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Filter out retracted papers, editorial/erratum noise, and optional preprints."""
    kept: list[dict[str, Any]] = []
    stats: dict[str, int] = {"retracted": 0, "noise": 0, "preprint": 0}

    for r in rows:
        pt = str(r.get("pub_type") or "")
        title = str(r.get("title") or "")
        venue = str(r.get("venue") or "")
        r["is_retracted"] = detect_retracted(pt, title, r.get("is_retracted"))
        r["is_preprint"] = "Y" if str(r.get("is_preprint") or "").upper() == "Y" else detect_preprint(pt, venue)

        if not keep_retracted and r["is_retracted"] == "Y":
            stats["retracted"] += 1
            continue
        if not keep_noise and is_noise_pub_type(pt, title):
            stats["noise"] += 1
            continue
        if exclude_preprints and r["is_preprint"] == "Y":
            stats["preprint"] += 1
            continue
        kept.append(r)

    return kept, stats


def reconstruct_openalex_abstract(inv_index: dict[str, list[int]] | None) -> str:
    if not inv_index or not isinstance(inv_index, dict):
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            pos_map[pos] = word
    if not pos_map:
        return ""
    max_pos = max(pos_map.keys())
    words = [pos_map.get(i, "") for i in range(max_pos + 1)]
    text = " ".join(w for w in words if w)
    return re.sub(r"\s+", " ", text).strip()


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    s = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", s).strip()


def http_get_json(url: str, timeout: int = 30, retries: int = 2) -> dict[str, Any]:
    email = load_secret("ACADEMIC_EMAIL")
    ua = f"{USER_AGENT} (mailto:{email})" if email else USER_AGENT
    headers = {"User-Agent": ua, "Accept": "application/json"}
    ctx = ssl.create_default_context()

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
    # Query parameters and server messages may contain API keys, email or search terms.
    host = urllib.parse.urlsplit(url).hostname
    reason = f"HTTP {last_err.code}" if isinstance(last_err, urllib.error.HTTPError) else type(last_err).__name__
    raise RuntimeError(f"API request failed ({host}): {reason}") from None


def oa_auth_params() -> dict[str, str]:
    params: dict[str, str] = {}
    email = load_secret("ACADEMIC_EMAIL")
    api_key = load_secret("OPENALEX_API_KEY")
    if email:
        params["mailto"] = email
    if api_key:
        params["api_key"] = api_key
    return params


def openalex_work_to_row(
    w: dict[str, Any],
    track: str = "",
    snowball_dir: str = "",
    co_cited: int = 0,
    coupling: int = 0,
) -> dict[str, Any]:
    title = clean_text(w.get("display_name") or w.get("title") or "")
    ids = w.get("ids") or {}
    doi = normalize_doi(w.get("doi") or ids.get("doi") or "")
    pmid_raw = str(ids.get("pmid") or "")
    pmid = re.sub(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/", "", pmid_raw).strip("/") if pmid_raw else ""
    pmcid_raw = str(ids.get("pmcid") or "")
    pmcid = re.sub(r"^https?://www\.ncbi\.nlm\.nih\.gov/pmc/articles/", "", pmcid_raw).strip("/") if pmcid_raw else ""
    oa_id = str(w.get("id") or "").replace("https://openalex.org/", "")

    authorships = w.get("authorships") or []
    author_names = [
        (a.get("author") or {}).get("display_name", "").strip()
        for a in authorships[:8]
        if (a.get("author") or {}).get("display_name")
    ]
    if len(authorships) > 8:
        author_names.append("et al.")
    authors = ", ".join(author_names)

    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    venue = clean_text(src.get("display_name") or "")
    year = str(w.get("publication_year") or "")
    lang = detect_lang(title, w.get("language") or "")
    citations = safe_int(w.get("cited_by_count"), 0)
    oa_info = w.get("open_access") or {}
    is_oa = "Y" if oa_info.get("is_oa") else "N"
    pub_type = str(w.get("type") or "")
    is_preprint = detect_preprint(pub_type, venue)
    is_retracted = detect_retracted(pub_type, title, w.get("is_retracted"))
    abstract = reconstruct_openalex_abstract(w.get("abstract_inverted_index"))
    source_url = oa_info.get("oa_url") or (f"https://doi.org/{doi}" if doi else str(w.get("id") or ""))

    return {
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "pmid": pmid,
        "pmcid": pmcid,
        "openalex_id": oa_id,
        "lang": lang,
        "citations": citations,
        "is_oa": is_oa,
        "pub_type": pub_type,
        "is_preprint": is_preprint,
        "is_retracted": is_retracted,
        "authority": "",
        "track": track,
        "snowball_dir": snowball_dir,
        "co_cited_count": co_cited,
        "coupling_count": coupling,
        "source_url": source_url,
        "abstract": abstract,
    }


def epmc_item_to_row(item: dict[str, Any], track: str = "") -> dict[str, Any]:
    title = clean_text(item.get("title") or "")
    doi = normalize_doi(item.get("doi") or "")
    pmid = str(item.get("pmid") or "").strip()
    pmcid = str(item.get("pmcid") or "").strip()
    authors = clean_text(item.get("authorString") or "")
    year = str(item.get("pubYear") or "")
    jinfo = (item.get("journalInfo") or {}).get("journal") or {}
    venue = clean_text(jinfo.get("title") or item.get("journalTitle") or "")
    lang = detect_lang(title, item.get("language") or "")
    citations = safe_int(item.get("citedByCount"), 0)
    is_oa = "Y" if str(item.get("isOpenAccess") or "").upper() == "Y" or pmcid else "N"
    pub_types = (item.get("pubTypeList") or {}).get("pubType") or []
    pub_type = "; ".join(str(x) for x in pub_types[:4]) if isinstance(pub_types, list) else str(pub_types)
    is_preprint = detect_preprint(pub_type, venue, str(item.get("source") or ""))
    is_retracted = detect_retracted(pub_type, title)
    abstract = clean_text(item.get("abstractText") or "")
    if pmcid:
        source_url = f"https://europepmc.org/article/PMC/{pmcid}"
    elif pmid:
        source_url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    elif doi:
        source_url = f"https://doi.org/{doi}"
    else:
        source_url = ""

    return {
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "pmid": pmid,
        "pmcid": pmcid,
        "openalex_id": "",
        "lang": lang,
        "citations": citations,
        "is_oa": is_oa,
        "pub_type": pub_type,
        "is_preprint": is_preprint,
        "is_retracted": is_retracted,
        "authority": "",
        "track": track,
        "snowball_dir": "",
        "co_cited_count": 0,
        "coupling_count": 0,
        "source_url": source_url,
        "abstract": abstract,
    }


def _merge_two_rows(cur: dict[str, Any], incoming: dict[str, Any]) -> None:
    """Merge incoming duplicate into cur; prefer published version over preprint."""
    cur_pre = str(cur.get("is_preprint") or "") == "Y"
    inc_pre = str(incoming.get("is_preprint") or "") == "Y"

    # If cur is preprint and incoming is formally published, promote incoming core metadata
    if cur_pre and not inc_pre:
        for k in ("title", "doi", "pmid", "pmcid", "venue", "year", "pub_type", "source_url"):
            if incoming.get(k):
                cur[k] = incoming[k]
        cur["is_preprint"] = "N"
        cur["track"] = "; ".join(x for x in (cur.get("track"), "preprint_promoted") if x and "preprint_promoted" not in str(cur.get("track") or ""))
    else:
        for k in ("doi", "pmid", "pmcid", "openalex_id", "authors", "venue", "year", "pub_type", "source_url", "authority"):
            if incoming.get(k) and not cur.get(k):
                cur[k] = incoming[k]
        if not inc_pre:
            cur["is_preprint"] = "N"

    if str(incoming.get("is_retracted") or "") == "Y":
        cur["is_retracted"] = "Y"
    if len(str(incoming.get("abstract") or "")) > len(str(cur.get("abstract") or "")):
        cur["abstract"] = incoming["abstract"]
    cur["citations"] = max(safe_int(cur.get("citations"), 0), safe_int(incoming.get("citations"), 0))
    if incoming.get("is_oa") == "Y":
        cur["is_oa"] = "Y"
    if incoming.get("track") and str(incoming["track"]) not in str(cur.get("track") or ""):
        cur["track"] = "; ".join(x for x in (cur.get("track"), incoming["track"]) if x)

    if incoming.get("snowball_dir"):
        old_dirs = {d.strip() for d in str(cur.get("snowball_dir") or "").split("+") if d.strip()}
        new_dirs = {d.strip() for d in str(incoming.get("snowball_dir") or "").split("+") if d.strip()}
        combined = old_dirs | new_dirs
        if "backward" in combined and "forward" in combined:
            combined.discard("backward")
            combined.discard("forward")
            combined.add("both")
        cur["snowball_dir"] = "+".join(sorted(combined))

    cur["co_cited_count"] = max(safe_int(cur.get("co_cited_count"), 0), safe_int(incoming.get("co_cited_count"), 0))
    cur["coupling_count"] = max(safe_int(cur.get("coupling_count"), 0), safe_int(incoming.get("coupling_count"), 0))


def merge_dedup_rows(rows: list[dict[str, Any]], fuzzy_preprint: bool = True) -> list[dict[str, Any]]:
    by_doi: dict[str, int] = {}
    by_pmid: dict[str, int] = {}
    by_oa: dict[str, int] = {}
    by_title: dict[str, int] = {}
    fuzzy_buckets: dict[str, list[int]] = {}
    merged: list[dict[str, Any]] = []

    for raw_r in rows:
        r = dict(raw_r)
        doi = normalize_doi(str(r.get("doi") or ""))
        pmid = str(r.get("pmid") or "").strip()
        oa_id = str(r.get("openalex_id") or "").strip()
        nt = normalize_title(str(r.get("title") or ""))
        if not doi and not pmid and not oa_id and len(nt) < 6:
            continue

        idx: int | None = None
        if doi and doi in by_doi:
            idx = by_doi[doi]
        elif pmid and pmid in by_pmid:
            idx = by_pmid[pmid]
        elif oa_id and oa_id in by_oa:
            idx = by_oa[oa_id]
        elif len(nt) >= 8 and nt in by_title:
            idx = by_title[nt]
        elif fuzzy_preprint and len(nt) >= 16:
            # Lightweight fuzzy match: same 6-char prefix + high similarity + matching numbers
            bkey = nt[:6]
            r_nums = extract_title_numbers(str(r.get("title") or ""))
            r_auth = first_author_token(str(r.get("authors") or ""))
            r_year = safe_int(r.get("year"), 0)
            for cand_i in fuzzy_buckets.get(bkey, []):
                cand = merged[cand_i]
                cnt = normalize_title(str(cand.get("title") or ""))
                if abs(len(nt) - len(cnt)) > max(12, int(max(len(nt), len(cnt)) * 0.15)):
                    continue
                if extract_title_numbers(str(cand.get("title") or "")) != r_nums:
                    continue
                sim = difflib.SequenceMatcher(None, nt, cnt).ratio()
                if sim < 0.92:
                    continue
                c_auth = first_author_token(str(cand.get("authors") or ""))
                c_year = safe_int(cand.get("year"), 0)
                auth_ok = (not r_auth) or (not c_auth) or (r_auth == c_auth)
                year_ok = (not r_year) or (not c_year) or abs(r_year - c_year) <= 2
                # Merge if one is preprint OR similarity is very high (>=0.96) with matching author & year
                one_pre = (str(r.get("is_preprint") or "") == "Y") != (str(cand.get("is_preprint") or "") == "Y")
                if auth_ok and year_ok and (one_pre or sim >= 0.96):
                    idx = cand_i
                    break

        if idx is not None:
            _merge_two_rows(merged[idx], r)
            cur = merged[idx]
            c_doi = normalize_doi(str(cur.get("doi") or ""))
            c_pmid = str(cur.get("pmid") or "").strip()
            c_oa = str(cur.get("openalex_id") or "").strip()
            if c_doi:
                by_doi[c_doi] = idx
            if c_pmid:
                by_pmid[c_pmid] = idx
            if c_oa:
                by_oa[c_oa] = idx
            continue

        new_idx = len(merged)
        merged.append(r)
        if doi:
            by_doi[doi] = new_idx
        if pmid:
            by_pmid[pmid] = new_idx
        if oa_id:
            by_oa[oa_id] = new_idx
        if len(nt) >= 8:
            by_title[nt] = new_idx
        if len(nt) >= 16:
            fuzzy_buckets.setdefault(nt[:6], []).append(new_idx)

    return merged


def read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            out = {k: r.get(k, "") for k in CSV_FIELDS}
            writer.writerow(out)


# ---------------------------------------------------------------------------
# Subcommand 1: venues (Authority Anchoring)
# ---------------------------------------------------------------------------
def cmd_venues(args: argparse.Namespace) -> int:
    filters = ["is_retracted:false"]
    if args.from_year:
        filters.append(f"from_publication_date:{args.from_year}-01-01")
    if args.lang and args.lang != "all":
        filters.append(f"language:{args.lang}")

    def oa_group(group_field: str) -> list[dict[str, Any]]:
        params = oa_auth_params()
        params["search"] = args.query
        if filters:
            params["filter"] = ",".join(filters)
        params["group_by"] = group_field
        url = f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}"
        data = http_get_json(url)
        return (data.get("group_by") or [])[: args.top]

    sources = oa_group("primary_location.source.id")
    authors = oa_group("authorships.author.id")
    insts = oa_group("authorships.institutions.id")

    params = oa_auth_params()
    params["search"] = args.query
    if filters:
        params["filter"] = ",".join(filters)
    params["sort"] = "cited_by_count:desc"
    params["per-page"] = str(min(args.top, 15))
    seed_data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
    seeds = [openalex_work_to_row(w, track="seed") for w in (seed_data.get("results") or [])]

    lines: list[str] = [
        "# 领域权威坐标侦察报告",
        "",
        f"- **检索主题**：`{args.query}`",
        f"- **起始年份**：{args.from_year or '不限'} | **语种**：{args.lang}",
        f"- **OpenAlex 命中总数**：{seed_data.get('meta', {}).get('count', 'N/A')}",
        "",
        "## 一、核心权威期刊 / 会议（Top Venues）",
        "",
        "| 排名 | 期刊 / 来源 | 发文量 |",
        "| :--- | :--- | :--- |",
    ]
    for i, item in enumerate(sources, 1):
        name = clean_text(item.get("key_display_name") or item.get("key") or "")
        if name.lower() == "unknown":
            continue
        lines.append(f"| {i} | {name} | {item.get('count', 0)} |")

    lines.extend([
        "",
        "## 二、高产核心作者（Top Authors）",
        "",
        "| 排名 | 作者 | 发文量 |",
        "| :--- | :--- | :--- |",
    ])
    for i, item in enumerate(authors, 1):
        lines.append(f"| {i} | {clean_text(item.get('key_display_name') or '')} | {item.get('count', 0)} |")

    lines.extend([
        "",
        "## 三、核心研究机构（Top Institutions）",
        "",
        "| 排名 | 机构 | 发文量 |",
        "| :--- | :--- | :--- |",
    ])
    for i, item in enumerate(insts, 1):
        lines.append(f"| {i} | {clean_text(item.get('key_display_name') or '')} | {item.get('count', 0)} |")

    lines.extend([
        "",
        "## 四、高被引种子文献（Top Cited Seeds）",
        "",
        "| 年份 | 被引 | OA | 期刊 | 标题 | DOI |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for s in seeds:
        t = s["title"].replace("|", "\\|")
        v = s["venue"].replace("|", "\\|")
        lines.append(f"| {s['year']} | {s['citations']} | {s['is_oa']} | {v} | {t} | {s['doi']} |")

    report = "\n".join(lines) + "\n"
    if args.out:
        out_path = Path(args.out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"[ok] 权威坐标报告已写入：{out_path}")
    else:
        print(report)
    return 0


# ---------------------------------------------------------------------------
# Subcommand 2: search (Europe PMC + OpenAlex)
# ---------------------------------------------------------------------------
def search_epmc(query: str, from_year: int | None, to_year: int | None, limit: int, sort: str, lang: str, track: str) -> list[dict[str, Any]]:
    q_parts = [f"({query})"]
    if from_year or to_year:
        fy = from_year or 1900
        ty = to_year or 2030
        q_parts.append(f"(PUB_YEAR:[{fy} TO {ty}])")
    if lang == "zh":
        q_parts.append('(LANG:"chi" OR LANG:"zh")')
    elif lang == "en":
        q_parts.append('(LANG:"eng")')
    full_q = " AND ".join(q_parts)

    sort_param = ""
    if sort == "citations":
        sort_param = "CITED desc"
    elif sort == "date":
        sort_param = "P_PDATE_D desc"

    results: list[dict[str, Any]] = []
    cursor = "*"
    while len(results) < limit:
        page_size = min(100, limit - len(results))
        params = {
            "query": full_q,
            "resultType": "core",
            "pageSize": str(page_size),
            "cursorMark": cursor,
            "format": "json",
        }
        if sort_param:
            params["sort"] = sort_param
        url = f"{EPMC_BASE}?{urllib.parse.urlencode(params)}"
        data = http_get_json(url)
        batch = (data.get("resultList") or {}).get("result") or []
        if not batch:
            break
        for item in batch:
            results.append(epmc_item_to_row(item, track=track))
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        time.sleep(0.25)
    return results


def search_openalex(query: str, from_year: int | None, to_year: int | None, limit: int, sort: str, lang: str, track: str) -> list[dict[str, Any]]:
    filters = []
    if from_year:
        filters.append(f"from_publication_date:{from_year}-01-01")
    if to_year:
        filters.append(f"to_publication_date:{to_year}-12-31")
    if lang in {"en", "zh"}:
        filters.append(f"language:{lang}")

    sort_map = {
        "relevance": "relevance_score:desc",
        "citations": "cited_by_count:desc",
        "date": "publication_date:desc",
    }

    results: list[dict[str, Any]] = []
    page = 1
    while len(results) < limit:
        per_page = min(100, limit - len(results))
        params = oa_auth_params()
        params["search"] = query
        if filters:
            params["filter"] = ",".join(filters)
        params["sort"] = sort_map.get(sort, "relevance_score:desc")
        params["per-page"] = str(per_page)
        params["page"] = str(page)
        url = f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}"
        data = http_get_json(url)
        batch = data.get("results") or []
        if not batch:
            break
        for w in batch:
            results.append(openalex_work_to_row(w, track=track))
        if len(batch) < per_page:
            break
        page += 1
        time.sleep(0.25)
    return results


def cmd_search(args: argparse.Namespace) -> int:
    root = Path(args.topic_dir).resolve()
    sources = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
    all_rows: list[dict[str, Any]] = []

    if args.lang == "zh" and re.search(r"[\u4e00-\u9fff]", args.query or ""):
        print("[tip] --lang zh 筛选论文语种。建议用英文检索式补查国际库，中文库导出题录可用 import-cn 导入。", file=sys.stderr)

    if "epmc" in sources:
        try:
            epmc_rows = search_epmc(
                args.query, args.from_year, args.to_year, args.limit, args.sort, args.lang, args.tag
            )
            print(f"[epmc] 召回 {len(epmc_rows)} 条")
            all_rows.extend(epmc_rows)
        except Exception as e:
            print(f"[warn] Europe PMC 检索失败：{e}", file=sys.stderr)

    if "openalex" in sources:
        try:
            oa_rows = search_openalex(
                args.query, args.from_year, args.to_year, args.limit, args.sort, args.lang, args.tag
            )
            print(f"[openalex] 召回 {len(oa_rows)} 条")
            all_rows.extend(oa_rows)
        except Exception as e:
            print(f"[warn] OpenAlex 检索失败：{e}", file=sys.stderr)

    merged = merge_dedup_rows(all_rows)
    merged, pf_stats = apply_rule_prefilter(
        merged,
        keep_noise=args.keep_noise,
        exclude_preprints=args.exclude_preprints,
    )
    if any(pf_stats.values()):
        print(
            f"[prefilter] 规则剔除：撤稿 {pf_stats['retracted']} 条 | "
            f"噪声类型(Erratum/Letter/Editorial等) {pf_stats['noise']} 条 | "
            f"预印本 {pf_stats['preprint']} 条"
        )

    if args.venue:
        pat = re.compile(args.venue, re.IGNORECASE)
        before = len(merged)
        merged = [r for r in merged if pat.search(str(r.get("venue") or ""))]
        print(f"[filter] 期刊匹配 `{args.venue}`：{before} -> {len(merged)} 条")

    out_path = Path(args.out) if args.out else (root / "01_raw" / "exports" / f"search_{args.tag}.csv")
    if not out_path.is_absolute():
        out_path = (root / out_path).resolve()

    if args.append and out_path.exists():
        with out_path.open("r", encoding="utf-8-sig", newline="") as f:
            existing = list(csv.DictReader(f))
        merged = merge_dedup_rows(existing + merged)

    write_csv(out_path, merged)
    with_abs = sum(1 for r in merged if has_valid_abstract(r))
    pre_cnt = sum(1 for r in merged if str(r.get("is_preprint") or "") == "Y")
    zh_cnt = sum(1 for r in merged if str(r.get("lang") or "") == "zh")
    print(f"[ok] 去重过滤后输出 {len(merged)} 条（含摘要 {with_abs} 条，中文 {zh_cnt} 条，预印本 {pre_cnt} 条）-> {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 3: import-cn (CNKI / Wanfang batch export importer)
# ---------------------------------------------------------------------------
def _extract_year(raw: str) -> str:
    m = re.search(r"(19|20)\d{2}", raw or "")
    return m.group(0) if m else ""


def _build_cn_row(
    *,
    title: str,
    authors: str,
    year: str,
    venue: str,
    doi: str,
    abstract: str,
    pub_type: str,
    source_url: str,
    track: str,
) -> dict[str, Any]:
    title_c = clean_text(title)
    doi_c = normalize_doi(doi)
    venue_c = clean_text(venue)
    pt_c = clean_text(pub_type) or "journal-article"
    lang = detect_lang(title_c, "zh" if re.search(r"[\u4e00-\u9fff]", title_c + venue_c + abstract) else "")
    return {
        "title": title_c,
        "authors": clean_text(authors),
        "year": _extract_year(year),
        "venue": venue_c,
        "doi": doi_c,
        "pmid": "",
        "pmcid": "",
        "openalex_id": "",
        "lang": lang,
        "citations": 0,
        "is_oa": "N",
        "pub_type": pt_c,
        "is_preprint": detect_preprint(pt_c, venue_c),
        "is_retracted": detect_retracted(pt_c, title_c),
        "authority": "",
        "track": track,
        "snowball_dir": "",
        "co_cited_count": 0,
        "coupling_count": 0,
        "source_url": source_url or (f"https://doi.org/{doi_c}" if doi_c else ""),
        "abstract": clean_text(abstract),
    }


def parse_ris_text(text: str, track: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cur: dict[str, list[str]] = {}
    last_tag = ""

    def flush() -> None:
        if not cur:
            return
        title = " ".join(cur.get("TI") or cur.get("T1") or [])
        if not title.strip():
            cur.clear()
            return
        authors = "; ".join(cur.get("AU") or cur.get("A1") or [])
        venue = " ".join(cur.get("JO") or cur.get("JF") or cur.get("T2") or cur.get("JA") or [])
        year = " ".join(cur.get("PY") or cur.get("Y1") or cur.get("DA") or [])
        doi = " ".join(cur.get("DO") or [])
        abstract = " ".join(cur.get("AB") or cur.get("N2") or [])
        pub_type = " ".join(cur.get("TY") or [])
        url = " ".join(cur.get("UR") or cur.get("LK") or [])
        rows.append(
            _build_cn_row(
                title=title,
                authors=authors,
                year=year,
                venue=venue,
                doi=doi,
                abstract=abstract,
                pub_type=pub_type,
                source_url=url,
                track=track,
            )
        )
        cur.clear()

    for line in text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.*)$", line)
        if m:
            tag, val = m.group(1), m.group(2).strip()
            if tag == "ER":
                flush()
                last_tag = ""
            else:
                cur.setdefault(tag, []).append(val)
                last_tag = tag
        elif line.strip() and last_tag and last_tag in cur:
            cur[last_tag][-1] += " " + line.strip()
    flush()
    return rows


def parse_refworks_or_enw_text(text: str, track: str) -> list[dict[str, Any]]:
    """Parse CNKI RefWorks/NoteExpress (.txt), EndNote (.enw), or CNKI key-value export (.txt)."""
    rows: list[dict[str, Any]] = []

    # Check if EndNote %T format
    if re.search(r"^%T\s+", text, re.MULTILINE):
        blocks = re.split(r"\n\s*\n+", text.strip())
        for blk in blocks:
            cur: dict[str, list[str]] = {}
            for line in blk.splitlines():
                m = re.match(r"^%([A-Za-z0-9])\s+(.*)$", line.strip())
                if m:
                    cur.setdefault(m.group(1), []).append(m.group(2).strip())
            title = " ".join(cur.get("T") or [])
            if not title:
                continue
            rows.append(
                _build_cn_row(
                    title=title,
                    authors="; ".join(cur.get("A") or []),
                    year=" ".join(cur.get("D") or []),
                    venue=" ".join(cur.get("J") or cur.get("B") or []),
                    doi=" ".join(cur.get("R") or []),
                    abstract=" ".join(cur.get("X") or []),
                    pub_type=" ".join(cur.get("0") or []),
                    source_url=" ".join(cur.get("U") or []),
                    track=track,
                )
            )
        return rows

    # Check if CNKI RefWorks (RT / T1 / A1 / JF / YR / AB / DO)
    if re.search(r"^(?:RT|T1)\s+", text, re.MULTILINE):
        blocks = re.split(r"(?=^RT\s+)", text.strip(), flags=re.MULTILINE)
        for blk in blocks:
            cur = {}
            last_tag = ""
            for line in blk.splitlines():
                m = re.match(r"^([A-Z][A-Z0-9])\s+(.*)$", line)
                if m:
                    last_tag = m.group(1)
                    cur.setdefault(last_tag, []).append(m.group(2).strip())
                elif line.strip() and last_tag and last_tag in cur:
                    cur[last_tag][-1] += " " + line.strip()
            title = " ".join(cur.get("T1") or cur.get("TI") or [])
            if not title:
                continue
            rows.append(
                _build_cn_row(
                    title=title,
                    authors="; ".join(cur.get("A1") or cur.get("AU") or []),
                    year=" ".join(cur.get("YR") or cur.get("PY") or []),
                    venue=" ".join(cur.get("JF") or cur.get("JO") or cur.get("T2") or []),
                    doi=" ".join(cur.get("DO") or []),
                    abstract=" ".join(cur.get("AB") or []),
                    pub_type=" ".join(cur.get("RT") or []),
                    source_url=" ".join(cur.get("LK") or cur.get("UR") or []),
                    track=track,
                )
            )
        return rows

    # CNKI custom text key-value export (Title-题名: ... / Author-作者: ... / Summary-摘要: ...)
    blocks = re.split(r"\n\s*\n+", text.strip())
    for blk in blocks:
        kv: dict[str, str] = {}
        last_k = ""
        for line in blk.splitlines():
            m = re.match(r"^([A-Za-z\u4e00-\u9fff\-]+)\s*[:：]\s*(.*)$", line.strip())
            if m:
                last_k = m.group(1).strip().lower()
                kv[last_k] = m.group(2).strip()
            elif line.strip() and last_k:
                kv[last_k] = kv.get(last_k, "") + " " + line.strip()
        title = kv.get("title-题名") or kv.get("题名") or kv.get("title") or kv.get("标题") or ""
        if not title:
            continue
        rows.append(
            _build_cn_row(
                title=title,
                authors=kv.get("author-作者") or kv.get("作者") or kv.get("author") or "",
                year=kv.get("pubtime-发表时间") or kv.get("year-年") or kv.get("发表时间") or kv.get("年份") or kv.get("年") or "",
                venue=kv.get("source-文献来源") or kv.get("文献来源") or kv.get("期刊") or kv.get("刊名") or kv.get("source") or "",
                doi=kv.get("doi") or "",
                abstract=kv.get("summary-摘要") or kv.get("摘要") or kv.get("abstract") or "",
                pub_type=kv.get("srcdatabase-来源库") or kv.get("文献类型") or "journal-article",
                source_url=kv.get("url") or kv.get("网址") or "",
                track=track,
            )
        )
    return rows


def parse_cn_csv(path: Path, track: str) -> list[dict[str, Any]]:
    text = read_text_auto(path)
    reader = csv.DictReader(text.splitlines())
    rows: list[dict[str, Any]] = []

    def pick(r: dict[str, Any], keys: tuple[str, ...]) -> str:
        low_map = {str(k).strip().lower(): str(v or "").strip() for k, v in r.items() if k is not None}
        for k in keys:
            val = low_map.get(k.lower(), "")
            if val:
                return val
        return ""

    for r in reader:
        title = pick(r, ("title", "title-题名", "题名", "标题", "篇名", "论文题名"))
        if not title:
            continue
        rows.append(
            _build_cn_row(
                title=title,
                authors=pick(r, ("authors", "author", "author-作者", "作者", "第一作者")),
                year=pick(r, ("year", "pubtime-发表时间", "year-年", "发表时间", "年份", "出版年", "年")),
                venue=pick(r, ("venue", "journal", "source-文献来源", "文献来源", "期刊", "刊名", "来源", "出版源")),
                doi=pick(r, ("doi", "doi号")),
                abstract=pick(r, ("abstract", "summary-摘要", "摘要", "中文摘要")),
                pub_type=pick(r, ("pub_type", "srcdatabase-来源库", "文献类型", "类型")) or "journal-article",
                source_url=pick(r, ("source_url", "url", "链接", "网址")),
                track=track,
            )
        )
    return rows


def cmd_import_cn(args: argparse.Namespace) -> int:
    root = Path(args.topic_dir).resolve()
    imported: list[dict[str, Any]] = []

    for raw_src in args.sources:
        p = Path(raw_src)
        if not p.is_absolute():
            p = (root / p).resolve()
        if not p.exists():
            print(f"[warn] 找不到导出文件：{p}", file=sys.stderr)
            continue

        suf = p.suffix.lower()
        if suf == ".csv":
            batch = parse_cn_csv(p, track=args.tag)
        elif suf == ".ris":
            batch = parse_ris_text(read_text_auto(p), track=args.tag)
        else:
            txt = read_text_auto(p)
            if re.search(r"^TY\s*-\s*", txt, re.MULTILINE):
                batch = parse_ris_text(txt, track=args.tag)
            else:
                batch = parse_refworks_or_enw_text(txt, track=args.tag)
        print(f"[import-cn] {p.name}: 解析 {len(batch)} 条")
        imported.extend(batch)

    if not imported:
        print("[warn] 未解析到有效中文题录，请检查导出格式（支持 CNKI/万方 RIS、RefWorks/EndNote TXT、CSV）。", file=sys.stderr)
        return 1

    merged = merge_dedup_rows(imported)
    merged, pf_stats = apply_rule_prefilter(
        merged,
        keep_noise=args.keep_noise,
        exclude_preprints=args.exclude_preprints,
    )
    if any(pf_stats.values()):
        print(
            f"[prefilter] 规则剔除：撤稿 {pf_stats['retracted']} 条 | "
            f"噪声类型 {pf_stats['noise']} 条 | 预印本 {pf_stats['preprint']} 条"
        )

    out_path = Path(args.out) if args.out else (root / "01_raw" / "exports" / "candidates.csv")
    if not out_path.is_absolute():
        out_path = (root / out_path).resolve()

    if args.append and out_path.exists():
        with out_path.open("r", encoding="utf-8-sig", newline="") as f:
            existing = list(csv.DictReader(f))
        merged = merge_dedup_rows(existing + merged)

    write_csv(out_path, merged)
    with_abs = sum(1 for r in merged if has_valid_abstract(r))
    zh_cnt = sum(1 for r in merged if str(r.get("lang") or "") == "zh")
    print(f"[ok] 合并输出 {len(merged)} 条（中文 {zh_cnt} 条，含摘要 {with_abs} 条）-> {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 4: check-recall (Sentinel Paper Recall Check)
# ---------------------------------------------------------------------------
def parse_sentinels_from_authority_map(path: Path, top_n: int = 10) -> list[dict[str, str]]:
    sentinels: list[dict[str, str]] = []
    in_seeds = False
    for line in read_text_auto(path).splitlines():
        if "高被引种子文献" in line or "Top Cited Seeds" in line:
            in_seeds = True
            continue
        if in_seeds and line.startswith("## "):
            break
        if in_seeds and line.startswith("|") and not line.startswith("| 年份") and not line.startswith("| :---"):
            parts = [c.strip() for c in line.strip("|").split("|")]
            if len(parts) >= 6:
                sentinels.append({"title": parts[4].replace("\\|", "|"), "doi": normalize_doi(parts[5])})
                if len(sentinels) >= top_n:
                    break
    return sentinels


def parse_sentinels_file(path: Path) -> list[dict[str, str]]:
    sentinels: list[dict[str, str]] = []
    if path.suffix.lower() == ".csv":
        for r in csv.DictReader(read_text_auto(path).splitlines()):
            sentinels.append({
                "title": (r.get("title") or r.get("Title") or r.get("题名") or "").strip(),
                "doi": normalize_doi(r.get("doi") or r.get("DOI") or ""),
            })
    elif path.suffix.lower() == ".md" and "高被引种子文献" in read_text_auto(path):
        return parse_sentinels_from_authority_map(path)
    else:
        for raw_line in read_text_auto(path).splitlines():
            line = raw_line.strip().lstrip("-*0123456789. ")
            if not line or line.startswith("#"):
                continue
            m_doi = re.search(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", line)
            doi = normalize_doi(m_doi.group(1)) if m_doi else ""
            title = re.sub(r"(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/\S+", "", line).strip(" |,-")
            sentinels.append({"title": title, "doi": doi})
    return [s for s in sentinels if s.get("title") or s.get("doi")]


def cmd_check_recall(args: argparse.Namespace) -> int:
    root = Path(args.topic_dir).resolve()
    cand_path = Path(args.candidates) if args.candidates else (root / "01_raw" / "exports" / "candidates.csv")
    if not cand_path.is_absolute():
        cand_path = (root / cand_path).resolve()
    if not cand_path.exists():
        print(f"ERROR: 找不到候选文件 {cand_path}", file=sys.stderr)
        return 1

    with cand_path.open("r", encoding="utf-8-sig", newline="") as f:
        cands = list(csv.DictReader(f))

    cand_dois = {normalize_doi(str(r.get("doi") or "")) for r in cands if r.get("doi")}
    cand_titles = [normalize_title(str(r.get("title") or "")) for r in cands if r.get("title")]
    cand_title_set = set(cand_titles)

    sentinels: list[dict[str, str]] = []
    if args.sentinels:
        sp = Path(args.sentinels)
        if not sp.is_absolute():
            sp = (root / sp).resolve()
        if not sp.exists():
            print(f"ERROR: 找不到哨兵文件 {sp}", file=sys.stderr)
            return 1
        sentinels.extend(parse_sentinels_file(sp))
    if args.from_authority_map:
        ap = Path(args.from_authority_map)
        if not ap.is_absolute():
            ap = (root / ap).resolve()
        if ap.exists():
            sentinels.extend(parse_sentinels_from_authority_map(ap, top_n=args.top))
    if not sentinels:
        default_map = root / "01_raw" / "exports" / "00_authority_map.md"
        if default_map.exists():
            sentinels = parse_sentinels_from_authority_map(default_map, top_n=args.top)
        else:
            print("ERROR: 请提供 --sentinels 或先运行 venues 生成 00_authority_map.md", file=sys.stderr)
            return 1

    hit = 0
    missed: list[dict[str, str]] = []
    for s in sentinels:
        sd = normalize_doi(s.get("doi") or "")
        st = normalize_title(s.get("title") or "")
        matched = False
        if sd and sd in cand_dois:
            matched = True
        elif st and st in cand_title_set:
            matched = True
        elif len(st) >= 14:
            for ct in cand_titles:
                if len(ct) >= 14 and difflib.SequenceMatcher(None, st, ct).ratio() >= 0.88:
                    matched = True
                    break
        if matched:
            hit += 1
        else:
            missed.append(s)

    total = len(sentinels)
    rate = (hit / total * 100.0) if total else 0.0
    print(f"[check-recall] 哨兵文献召回率：{hit} / {total} ({rate:.1f}%)  [候选池共 {len(cands)} 条]")
    if missed:
        print("[missed] 以下哨兵文献未被当前检索式捞回（建议检查同义词/MeSH词或补通道检索）：")
        for m in missed:
            print(f"  - {m.get('title') or '(无标题)'}  {('DOI:' + m['doi']) if m.get('doi') else ''}")
    else:
        print("[ok] 全部哨兵文献均已命中，检索式召回覆盖良好。")
    return 0


# ---------------------------------------------------------------------------
# Subcommand 5: snowball (Co-citation + Dual-Track Forward + Bibliographic Coupling)
# ---------------------------------------------------------------------------
def resolve_meta_to_openalex(
    papers: dict[str, dict[str, Any]],
    seed_filter: set[str] | None,
    enable_title_fallback: bool = True,
) -> dict[str, dict[str, Any]]:
    """Resolve papers in meta.json to OpenAlex work objects via DOI -> PMID -> Title fallback."""
    resolved: dict[str, dict[str, Any]] = {}
    doi_to_pids: dict[str, list[str]] = {}
    pmid_to_pids: dict[str, list[str]] = {}
    target_pids: list[str] = []

    for pid, info in papers.items():
        if seed_filter and pid.upper() not in seed_filter:
            continue
        target_pids.append(pid)
        d = normalize_doi(str(info.get("doi") or info.get("doi_or_url") or ""))
        if d:
            doi_to_pids.setdefault(d, []).append(pid)
        pm = str(info.get("pmid") or "").strip()
        if pm:
            pmid_to_pids.setdefault(pm, []).append(pid)

    # 1. Batch lookup by DOI (up to 40 per call)
    dois = list(doi_to_pids.keys())
    for i in range(0, len(dois), 40):
        chunk = dois[i : i + 40]
        filt = "doi:" + "|".join(f"https://doi.org/{d}" for d in chunk)
        params = oa_auth_params()
        params["filter"] = filt
        params["per-page"] = "100"
        try:
            data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
            for w in data.get("results") or []:
                wd = normalize_doi(w.get("doi") or "")
                for pid in doi_to_pids.get(wd, []):
                    resolved[pid] = w
        except Exception as e:
            print(f"[warn] OpenAlex DOI 批量解析失败：{e}", file=sys.stderr)
        time.sleep(0.25)

    # 2. Fallback batch lookup by PMID
    unresolved_pmids = [pm for pm, pids in pmid_to_pids.items() if any(p not in resolved for p in pids)]
    for i in range(0, len(unresolved_pmids), 40):
        chunk = unresolved_pmids[i : i + 40]
        filt = "pmid:" + "|".join(chunk)
        params = oa_auth_params()
        params["filter"] = filt
        params["per-page"] = "100"
        try:
            data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
            for w in data.get("results") or []:
                pm_raw = str((w.get("ids") or {}).get("pmid") or "")
                pm = re.sub(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/", "", pm_raw).strip("/")
                for pid in pmid_to_pids.get(pm, []):
                    if pid not in resolved:
                        resolved[pid] = w
        except Exception as e:
            print(f"[warn] OpenAlex PMID 批量解析失败：{e}", file=sys.stderr)
        time.sleep(0.25)

    # 3. Title fallback for remaining unresolved papers (especially Chinese papers without DOI/PMID)
    if enable_title_fallback:
        unresolved_pids = [pid for pid in target_pids if pid not in resolved]
        title_hits = 0
        for pid in unresolved_pids:
            info = papers.get(pid) or {}
            raw_title = str(info.get("title") or "").strip()
            nt = normalize_title(raw_title)
            if len(nt) < 6:
                continue
            target_year = safe_int(info.get("year"), 0)
            params = oa_auth_params()
            params["search"] = raw_title
            params["per-page"] = "5"
            try:
                data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
                for w in data.get("results") or []:
                    wt = normalize_title(clean_text(w.get("display_name") or w.get("title") or ""))
                    if not wt:
                        continue
                    sim = 1.0 if wt == nt else difflib.SequenceMatcher(None, nt, wt).ratio()
                    w_year = safe_int(w.get("publication_year"), 0)
                    year_ok = (not target_year) or (not w_year) or abs(target_year - w_year) <= 1
                    if (sim >= 0.94 and year_ok) or (wt == nt):
                        resolved[pid] = w
                        title_hits += 1
                        break
            except Exception:
                pass
            time.sleep(0.2)
        if title_hits:
            print(f"[snowball] 标题回退额外映射到 OpenAlex {title_hits} 篇（含无 DOI 中文文献）")

    return resolved


def cmd_snowball(args: argparse.Namespace) -> int:
    root = Path(args.topic_dir).resolve()
    meta_path = root / "meta.json"
    if not meta_path.exists():
        print(f"ERROR: 找不到 {meta_path}", file=sys.stderr)
        return 1

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    papers: dict[str, dict[str, Any]] = meta.get("papers") or {}
    if not papers:
        print("ERROR: meta.json 中没有已登记文献，请先运行 register_papers.py", file=sys.stderr)
        return 1

    existing_dois = {
        normalize_doi(str(v.get("doi") or v.get("doi_or_url") or ""))
        for v in papers.values()
        if v.get("doi") or v.get("doi_or_url")
    }
    existing_pmids = {str(v.get("pmid") or "").strip() for v in papers.values() if v.get("pmid")}
    existing_titles = {normalize_title(str(v.get("title") or "")) for v in papers.values() if v.get("title")}

    seed_filter = (
        {s.strip().upper() for s in args.seeds.split(",") if s.strip()} if args.seeds else None
    )
    resolved = resolve_meta_to_openalex(papers, seed_filter, enable_title_fallback=not args.no_title_fallback)
    existing_oa_ids = {str(w.get("id") or "").replace("https://openalex.org/", "") for w in resolved.values()}

    zh_total = sum(1 for pid, info in papers.items() if (not seed_filter or pid.upper() in seed_filter) and (info.get("lang") == "zh"))
    zh_mapped = sum(1 for pid in resolved if (papers.get(pid) or {}).get("lang") == "zh")
    print(f"[snowball] meta.json 共 {len(papers)} 篇，映射到 OpenAlex {len(resolved)} 篇（中文映射：{zh_mapped}/{zh_total}）。")
    if zh_total > zh_mapped:
        print(f"[info] 另有 {zh_total - zh_mapped} 篇中文文献未被 OpenAlex 收录引文，将自动跳过（无需强爬）。")

    candidates: list[dict[str, Any]] = []

    # 1. Backward Co-Citation (referenced_works)
    ref_counter: Counter[str] = Counter()
    for w in resolved.values():
        for ref_url in w.get("referenced_works") or []:
            wid = str(ref_url).replace("https://openalex.org/", "")
            if wid and wid not in existing_oa_ids:
                ref_counter[wid] += 1

    if len(resolved) >= 40 and args.min_cocite == 2:
        print(f"[tip] 当前已映射种子 {len(resolved)} 篇较大，若共引噪音偏多可调高 --min-cocite（如 {max(3, len(resolved)//15)}）。")

    top_backward = [
        (wid, cnt)
        for wid, cnt in ref_counter.most_common(args.max_backward * 2)
        if cnt >= args.min_cocite
    ][: args.max_backward]

    if not top_backward and ref_counter:
        max_cnt = ref_counter.most_common(1)[0][1]
        if args.allow_cocite_fallback:
            top_backward = ref_counter.most_common(min(25, args.max_backward))
            print(f"[warn] 无候选达到共引阈值 >= {args.min_cocite}（最高共引={max_cnt}），因启用 --allow-cocite-fallback 降级取前 {len(top_backward)} 条。")
        else:
            print(f"[warn] 无候选达到共引阈值 >= {args.min_cocite}（最高共引={max_cnt}），已严格保留阈值不静默绕过（如需降级可加 --allow-cocite-fallback）。")
    else:
        print(f"[backward] 发现高频共引候选 {len(top_backward)} 篇（阈值 >= {args.min_cocite}）")

    bw_ids = [wid for wid, _ in top_backward]
    bw_counts = dict(top_backward)
    for i in range(0, len(bw_ids), 40):
        chunk = bw_ids[i : i + 40]
        params = oa_auth_params()
        params["filter"] = "openalex:" + "|".join(chunk)
        params["per-page"] = "100"
        try:
            data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
            for w in data.get("results") or []:
                wid = str(w.get("id") or "").replace("https://openalex.org/", "")
                row = openalex_work_to_row(w, track="snowball_backward", snowball_dir="backward", co_cited=bw_counts.get(wid, 1))
                candidates.append(row)
        except Exception as e:
            print(f"[warn] Backward 元数据拉取失败：{e}", file=sys.stderr)
        time.sleep(0.25)

    # 2. Forward Dual-Track Citations (Top cited + Most recent citing works to capture new low-cited counter-evidence)
    seed_ranked = sorted(
        resolved.items(),
        key=lambda kv: safe_int(kv[1].get("cited_by_count"), 0),
        reverse=True,
    )[: args.forward_seeds]

    fw_cited_total = 0
    fw_recent_total = 0
    for pid, w in seed_ranked:
        wid = str(w.get("id") or "").replace("https://openalex.org/", "")
        if not wid:
            continue
        filt_parts = [f"cites:{wid}", "is_retracted:false"]
        if args.forward_from_year:
            filt_parts.append(f"from_publication_date:{args.forward_from_year}-01-01")
        filt_str = ",".join(filt_parts)

        # Track A: Top cited follow-ups
        if args.forward_per_seed > 0:
            params = oa_auth_params()
            params["filter"] = filt_str
            params["sort"] = "cited_by_count:desc"
            params["per-page"] = str(args.forward_per_seed)
            try:
                data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
                for cw in data.get("results") or []:
                    cwid = str(cw.get("id") or "").replace("https://openalex.org/", "")
                    if cwid in existing_oa_ids:
                        continue
                    candidates.append(
                        openalex_work_to_row(cw, track=f"snowball_forward_cited:{pid}", snowball_dir="forward", co_cited=1)
                    )
                    fw_cited_total += 1
            except Exception as e:
                print(f"[warn] Forward(cited) 拉取失败 ({pid}/{wid})：{e}", file=sys.stderr)
            time.sleep(0.2)

        # Track B: Most recent citing works (catches brand-new low-cited papers / counter-evidence)
        if args.forward_recent_per_seed > 0:
            params = oa_auth_params()
            params["filter"] = filt_str
            params["sort"] = "publication_date:desc"
            params["per-page"] = str(args.forward_recent_per_seed)
            try:
                data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
                for cw in data.get("results") or []:
                    cwid = str(cw.get("id") or "").replace("https://openalex.org/", "")
                    if cwid in existing_oa_ids:
                        continue
                    candidates.append(
                        openalex_work_to_row(cw, track=f"snowball_forward_recent:{pid}", snowball_dir="forward", co_cited=1)
                    )
                    fw_recent_total += 1
            except Exception as e:
                print(f"[warn] Forward(recent) 拉取失败 ({pid}/{wid})：{e}", file=sys.stderr)
            time.sleep(0.2)

    print(
        f"[forward] 基于 Top {len(seed_ranked)} 篇种子（{args.forward_from_year}+）双轨召回："
        f"高被引施引 {fw_cited_total} 条 + 最新发表施引 {fw_recent_total} 条"
    )

    # 3. Bibliographic Coupling (finds external papers sharing >= min_coupling core references with our seed set)
    if not args.no_coupling and ref_counter:
        core_refs = [wid for wid, _ in ref_counter.most_common(args.coupling_refs)]
        coupling_hits: Counter[str] = Counter()
        coupling_work_cache: dict[str, dict[str, Any]] = {}

        for ref_wid in core_refs:
            filt_parts = [f"cites:{ref_wid}", "is_retracted:false"]
            if args.forward_from_year:
                filt_parts.append(f"from_publication_date:{args.forward_from_year}-01-01")
            params = oa_auth_params()
            params["filter"] = ",".join(filt_parts)
            params["sort"] = "publication_date:desc"
            params["per-page"] = "25"
            try:
                data = http_get_json(f"{OPENALEX_BASE}/works?{urllib.parse.urlencode(params)}")
                for cw in data.get("results") or []:
                    cwid = str(cw.get("id") or "").replace("https://openalex.org/", "")
                    if not cwid or cwid in existing_oa_ids:
                        continue
                    coupling_hits[cwid] += 1
                    if cwid not in coupling_work_cache:
                        coupling_work_cache[cwid] = cw
            except Exception as e:
                print(f"[warn] Coupling 拉取失败 ({ref_wid})：{e}", file=sys.stderr)
            time.sleep(0.2)

        coupled = [(wid, cnt) for wid, cnt in coupling_hits.most_common(args.max_coupling) if cnt >= args.min_coupling]
        for wid, cnt in coupled:
            candidates.append(
                openalex_work_to_row(
                    coupling_work_cache[wid],
                    track="snowball_coupling",
                    snowball_dir="coupling",
                    coupling=cnt,
                )
            )
        print(f"[coupling] 基于前 {len(core_refs)} 篇高频参考文献做文献耦合，发现共享 >= {args.min_coupling} 篇的候选 {len(coupled)} 条")

    # Deduplicate, prefilter noise/retracted, and exclude anything already in meta.json
    merged = merge_dedup_rows(candidates)
    merged, pf_stats = apply_rule_prefilter(
        merged,
        keep_noise=args.keep_noise,
        exclude_preprints=args.exclude_preprints,
    )
    if any(pf_stats.values()):
        print(
            f"[prefilter] 雪球候选规则剔除：撤稿 {pf_stats['retracted']} 条 | "
            f"噪声类型 {pf_stats['noise']} 条 | 预印本 {pf_stats['preprint']} 条"
        )

    filtered: list[dict[str, Any]] = []
    for r in merged:
        d = normalize_doi(str(r.get("doi") or ""))
        pm = str(r.get("pmid") or "").strip()
        nt = normalize_title(str(r.get("title") or ""))
        if (d and d in existing_dois) or (pm and pm in existing_pmids) or (len(nt) >= 8 and nt in existing_titles):
            continue
        filtered.append(r)

    def _dir_priority(sdir: str) -> int:
        if "both" in sdir:
            return 4
        if "coupling" in sdir and ("backward" in sdir or "forward" in sdir):
            return 3
        if "backward" in sdir:
            return 2
        if "coupling" in sdir:
            return 2
        return 1

    filtered.sort(
        key=lambda r: (
            _dir_priority(str(r.get("snowball_dir") or "")),
            safe_int(r.get("co_cited_count"), 0) + safe_int(r.get("coupling_count"), 0),
            safe_int(r.get("citations"), 0),
        ),
        reverse=True,
    )

    out_path = Path(args.out) if args.out else (root / "01_raw" / "exports" / "snowball_candidates.csv")
    if not out_path.is_absolute():
        out_path = (root / out_path).resolve()
    write_csv(out_path, filtered)
    zh_out = sum(1 for r in filtered if str(r.get("lang") or "") == "zh")
    print(f"[ok] 三路滚雪球去重后净新增候选 {len(filtered)} 条（含中文 {zh_out} 条）-> {out_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 1a 权威侦察、多源检索、知网/万方导入、召回校验与三路雪球工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ven = sub.add_parser("venues", help="侦察本领域权威期刊、核心作者、机构与高被引种子文献")
    p_ven.add_argument("--query", required=True, help="主题检索词")
    p_ven.add_argument("--from-year", type=int, default=2018, help="起始年份（默认 2018）")
    p_ven.add_argument("--lang", choices=("all", "en", "zh"), default="all", help="语种过滤")
    p_ven.add_argument("--top", type=int, default=15, help="每类返回前 N 条（默认 15）")
    p_ven.add_argument("--out", help="输出 Markdown 报告路径（不填则打印到终端）")
    p_ven.set_defaults(func=cmd_venues)

    p_sch = sub.add_parser("search", help="Europe PMC + OpenAlex 多源检索，自动规则预过滤并输出带摘要去重 CSV")
    p_sch.add_argument("topic_dir", help="课题目录路径")
    p_sch.add_argument("--query", required=True, help="检索式")
    p_sch.add_argument("--sources", default="epmc,openalex", help="检索源（epmc,openalex，默认全选）")
    p_sch.add_argument("--from-year", type=int, default=None, help="起始年份")
    p_sch.add_argument("--to-year", type=int, default=None, help="截止年份")
    p_sch.add_argument("--limit", type=int, default=60, help="每个数据源最多返回条数（默认 60）")
    p_sch.add_argument("--sort", choices=("relevance", "citations", "date"), default="relevance", help="排序方式")
    p_sch.add_argument("--venue", default="", help="可选期刊名正则过滤")
    p_sch.add_argument("--lang", choices=("all", "en", "zh"), default="all", help="语种过滤")
    p_sch.add_argument("--tag", default="track", help="通道标签（用于输出文件名与 track 列）")
    p_sch.add_argument("--keep-noise", action="store_true", help="保留 Erratum/Letter/Editorial/Comment 等噪声类型")
    p_sch.add_argument("--exclude-preprints", action="store_true", help="自动剔除预印本（biomed 模式推荐）")
    p_sch.add_argument("--out", help="自定义输出 CSV 路径")
    p_sch.add_argument("--append", action="store_true", help="与已有输出 CSV 合并去重")
    p_sch.set_defaults(func=cmd_search)

    p_cn = sub.add_parser("import-cn", help="导入知网(CNKI)/万方批量导出的题录（RIS / RefWorks / EndNote / CSV）并入候选池")
    p_cn.add_argument("topic_dir", help="课题目录路径")
    p_cn.add_argument("--from", dest="sources", nargs="+", required=True, help="一个或多个知网/万方导出文件（.ris/.txt/.enw/.csv）")
    p_cn.add_argument("--tag", default="cn_export", help="通道标签（默认 cn_export）")
    p_cn.add_argument("--keep-noise", action="store_true", help="保留勘误/评论等噪声类型")
    p_cn.add_argument("--exclude-preprints", action="store_true", help="剔除预印本")
    p_cn.add_argument("--out", help="输出 CSV 路径（默认 01_raw/exports/candidates.csv）")
    p_cn.add_argument("--append", action="store_true", help="与已有 candidates.csv 合并去重")
    p_cn.set_defaults(func=cmd_import_cn)

    p_chk = sub.add_parser("check-recall", help="哨兵文献召回校验：检查已知必引/种子论文是否已被检索式捞回")
    p_chk.add_argument("topic_dir", help="课题目录路径")
    p_chk.add_argument("--candidates", default="", help="候选 CSV 路径（默认 01_raw/exports/candidates.csv）")
    p_chk.add_argument("--sentinels", default="", help="自定义哨兵文献清单（每行标题或 DOI，或 CSV/MD）")
    p_chk.add_argument("--from-authority-map", default="", help="从 venues 报告（00_authority_map.md）自动读取高被引种子")
    p_chk.add_argument("--top", type=int, default=8, help="从 authority_map 最多取前 N 篇哨兵（默认 8）")
    p_chk.set_defaults(func=cmd_check_recall)

    p_sb = sub.add_parser("snowball", help="基于 meta.json 执行向后共引 + 双轨向前施引 + 文献耦合（含中文标题回退）")
    p_sb.add_argument("topic_dir", help="课题目录路径")
    p_sb.add_argument("--seeds", default="", help="可选逗号分隔种子编号（如 P001,P003），默认使用全部已登记文献")
    p_sb.add_argument("--min-cocite", type=int, default=2, help="向后共引最小频次阈值（默认 2）")
    p_sb.add_argument("--allow-cocite-fallback", action="store_true", help="无候选达标时允许降级取 Top 25（默认不静默绕过）")
    p_sb.add_argument("--max-backward", type=int, default=60, help="向后共引最多返回条数（默认 60）")
    p_sb.add_argument("--forward-from-year", type=int, default=2021, help="向前施引与文献耦合起始年份（默认 2021）")
    p_sb.add_argument("--forward-seeds", type=int, default=10, help="取被引最高的 N 篇作为向前施引种子（默认 10）")
    p_sb.add_argument("--forward-per-seed", type=int, default=15, help="每篇种子拉取前 N 篇高被引施引文献（默认 15）")
    p_sb.add_argument("--forward-recent-per-seed", type=int, default=10, help="每篇种子额外拉取前 N 篇最新发表施引文献（默认 10）")
    p_sb.add_argument("--no-coupling", action="store_true", help="关闭文献耦合（Bibliographic Coupling）通道")
    p_sb.add_argument("--coupling-refs", type=int, default=12, help="取前 N 篇高频共引上游文献做文献耦合（默认 12）")
    p_sb.add_argument("--min-coupling", type=int, default=2, help="文献耦合最少共享参考文献数（默认 2）")
    p_sb.add_argument("--max-coupling", type=int, default=40, help="文献耦合最多返回条数（默认 40）")
    p_sb.add_argument("--no-title-fallback", action="store_true", help="关闭无 DOI/PMID 文献的 OpenAlex 标题回退映射")
    p_sb.add_argument("--keep-noise", action="store_true", help="保留雪球中的噪声类型")
    p_sb.add_argument("--exclude-preprints", action="store_true", help="剔除雪球中的预印本")
    p_sb.add_argument("--out", help="输出 CSV 路径（默认 01_raw/exports/snowball_candidates.csv）")
    p_sb.set_defaults(func=cmd_snowball)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
