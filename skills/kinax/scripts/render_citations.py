#!/usr/bin/env python3
"""Render draft traceability anchors ([P001-p3-s2]) into formal citations & references.

Features:
- Checks source anchors when writing to 07_final/. Only drafts may use --allow-gap.
- Saves per-occurrence HTML and JSON maps in 06_draft/citation_maps/ for final Markdown.
- Validates every cited Pxxx exists in meta.json (exits non-zero on dangling citations).
- Merges adjacent or semicolon-separated anchors into clean clusters:
  - numeric style: [1, 2] + numbered reference list
  - apa style: (Author1, 2024; Author2, 2025) + alphabetical reference list
"""

from __future__ import annotations

import argparse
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
from collections import defaultdict
from pathlib import Path

GAP_RE = re.compile(r"\[MATERIAL\s+GAP[^\]]*\]", re.IGNORECASE)
SINGLE_ID_RE = re.compile(r"P(\d+)(?:-p\d+)?(?:-s\d+)?", re.IGNORECASE)
# Matches one or more consecutive bracketed anchor groups, e.g.:
# [P001-p3-s2], [P001-s4][P002-s5], [P001-s4; P002-s5]
CLUSTER_RE = re.compile(
    r"(?:\[\s*P\d+(?:-p\d+)?(?:-s\d+)?(?:\s*[;,]\s*P\d+(?:-p\d+)?(?:-s\d+)?)*\s*\])+",
    re.IGNORECASE,
)


def normalize_id(raw_num: str) -> str:
    n = int(raw_num)
    return f"P{n:03d}"


def format_reference_entry(pid: str, info: dict, display_year: str | None = None) -> str:
    authors = (info.get("authors") or info.get("short_author") or pid).strip()
    year = display_year or str(info.get("year") or "n.d.").strip()
    title = (info.get("title") or pid).strip()
    venue = (info.get("venue") or "").strip()
    doi_or_url = (info.get("doi_or_url") or "").strip()

    parts = [f"{authors} ({year}). {title}."]
    if venue:
        parts.append(f"*{venue}*.")
    if doi_or_url:
        parts.append(doi_or_url)
    return " ".join(parts)


def letter(index: int) -> str:
    suffix = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        suffix = chr(97 + remainder) + suffix
    return suffix


def author_year(cited: list[str], papers: dict) -> tuple[dict, dict, list[str]]:
    """Resolve only cited records. Keep bibliography, inline labels and mapping in agreement."""
    from paper_check import format_apa_inline, full_author

    def norm(s):
        return " ".join(s.split()).casefold()

    labels = {p: format_apa_inline(p, papers[p]) for p in cited}
    years = {p: str(papers[p].get("year") or "n.d.").strip() for p in cited}
    titles = {p: re.sub(r"^(?:the|an|a)\s+", "", norm(papers[p].get("title") or "")) for p in cited}
    authors = {p: full_author(papers[p]) for p in cited}
    by_author = defaultdict(list)
    by_label = defaultdict(list)
    for p in cited:
        by_author[norm(authors[p] or labels[p]), years[p]].append(p)
        by_label[norm(labels[p])].append(p)
    expand = set()
    for group in by_label.values():
        if len(group) > 1 and len({norm(authors[p]) for p in group}) > 1:
            expand.update(group)
    for group in by_author.values():
        if len(group) == 1 and group[0] not in expand:
            continue
        if any(not authors[p] or re.search(r"(?:\bet al\.?|等|…|\.{3}|待补全|unknown)$", authors[p], re.I)
               for p in group):
            raise ValueError("作者缩写冲突，请补齐有序作者名单：" + "、".join(group))
        if len(group) > 1:
            if (len({titles[p] for p in group}) != len(group)
                    or any(not titles[p] or not re.fullmatch(r"\d{4}", years[p]) for p in group)):
                raise ValueError("同作者题录无法区分，请核对年份、题名及重复登记：" + "、".join(group))
            for i, p in enumerate(sorted(group, key=titles.get), 1):
                years[p] += letter(i)
        # Even inconsistent short names for the same author list must yield one stem.
        stem = authors[group[0]] if expand.intersection(group) or len({labels[p] for p in group}) > 1 else (
            labels[group[0]].rsplit(", ", 1)[0])
        for p in group:
            labels[p] = f"{stem}, {years[p]}"
    if len({norm(s) for s in labels.values()}) != len(cited):
        raise ValueError("作者年份标签仍有重名，请核对完整作者与年份。")
    order = sorted(cited, key=lambda p: (norm(authors[p] or labels[p]), str(papers[p].get("year") or ""), titles[p]))
    return labels, years, order


def normalize_doi(raw: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return urllib.parse.unquote(s).strip().lower().rstrip(".,;)")


def _load_academic_email() -> str:
    val = os.environ.get("ACADEMIC_EMAIL", "").strip()
    if val:
        return val
    env_file = Path.home() / ".config" / "research-keys.env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == "ACADEMIC_EMAIL":
                    return v.strip().strip('"').strip("'")
    return ""


def _http_get_json(url: str, ua: str, timeout: int = 20) -> tuple[int, dict | None, str]:
    ctx = ssl.create_default_context()
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return getattr(resp, "status", 200), json.loads(resp.read().decode("utf-8", errors="replace")), ""
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            body = None
            try:
                body = json.loads(e.read().decode("utf-8", errors="replace"))
            except Exception:
                pass
            return e.code, body, f"HTTP {e.code}"
        except Exception as e:
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            return 0, None, type(e).__name__
    return 0, None, "retry_exhausted"


def verify_cited_dois(cited_order: list[str], papers: dict[str, dict]) -> dict:
    """Verify DOI registration via Handle API + Crossref metadata (stdlib only).

    Distinguishes missing vs inconclusive (transient network/rate errors) and
    flags title/year mismatches. Registration never proves claim support.
    """
    email = _load_academic_email()
    ua = f"KINAX-CiteVerify/2.0 (mailto:{email})" if email else "KINAX-CiteVerify/2.0"
    report: dict = {
        "scope": "DOI Handle registration + Crossref metadata identity (does not prove claim support or non-retraction)",
        "checked": 0,
        "no_doi": [],
        "registered": [],
        "missing": [],
        "inconclusive": [],
        "mismatches": [],
    }

    for pid in cited_order:
        info = papers.get(pid) or {}
        doi = normalize_doi(str(info.get("doi") or info.get("doi_or_url") or ""))
        if not doi or not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            report["no_doi"].append(pid)
            continue

        report["checked"] += 1
        enc_doi = urllib.parse.quote(doi, safe="/")
        status, payload, err = _http_get_json(f"https://doi.org/api/handles/{enc_doi}", ua)
        code = payload.get("responseCode") if isinstance(payload, dict) else None
        returned = normalize_doi(str(payload.get("handle") or "")) if isinstance(payload, dict) else ""

        if code == 100 and status in (200, 404) and returned == doi:
            report["missing"].append({"pid": pid, "doi": doi})
            time.sleep(0.3)
            continue
        if status != 200 or code != 1 or returned != doi:
            report["inconclusive"].append({"pid": pid, "doi": doi, "detail": err or f"status={status},code={code}"})
            time.sleep(0.3)
            continue

        # Crossref metadata identity check
        cr_url = f"https://api.crossref.org/works/{enc_doi}"
        if email:
            cr_url += "?" + urllib.parse.urlencode({"mailto": email})
        cr_status, cr_payload, _ = _http_get_json(cr_url, ua)
        cr_title = ""
        cr_year = ""
        if cr_status == 200 and isinstance(cr_payload, dict):
            msg = cr_payload.get("message") or {}
            titles = msg.get("title") or []
            cr_title = str(titles[0]) if isinstance(titles, list) and titles else ""
            for f in ("published-print", "published-online", "published", "issued"):
                dp = (msg.get(f) or {}).get("date-parts") or []
                if dp and dp[0]:
                    cr_year = str(dp[0][0])
                    break
            local_title = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(info.get("title") or "").lower())
            remote_title = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", cr_title.lower())
            local_year = str(info.get("year") or "").strip()
            title_sim = difflib.SequenceMatcher(None, local_title, remote_title).ratio() if (local_title and remote_title) else 1.0
            year_diff = bool(local_year and cr_year and local_year.isdigit() and cr_year.isdigit() and abs(int(local_year) - int(cr_year)) > 1)
            if (len(local_title) >= 12 and len(remote_title) >= 12 and title_sim < 0.55) or year_diff:
                report["mismatches"].append({
                    "pid": pid,
                    "doi": doi,
                    "local_title": info.get("title", ""),
                    "crossref_title": cr_title,
                    "local_year": local_year,
                    "crossref_year": cr_year,
                })

        report["registered"].append({"pid": pid, "doi": doi, "crossref_year": cr_year})
        time.sleep(0.4)

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="将草稿中的 [Pxxx-pY-sZ] 锚点渲染为正式引用与参考文献表")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--input", required=True, help="输入草稿路径（相对课题目录或绝对路径）")
    parser.add_argument("--output", required=True, help="输出终稿路径（相对课题目录或绝对路径）")
    parser.add_argument(
        "--style",
        choices=("numeric", "apa"),
        default="numeric",
        help="引用风格：numeric ([1]) 或 apa ((Author, Year))",
    )
    parser.add_argument("--allow-gap", action="store_true", help="仅允许 07_final/ 之外的草稿保留 [MATERIAL GAP]")
    parser.add_argument("--ref-heading", default=None, help="自定义参考文献标题（默认按风格自动选择）")
    parser.add_argument("--no-update-meta", action="store_true", help="不回写 meta.json 的 usage_status 与总目录 HTML")
    parser.add_argument("--map-only", action="store_true", help="只为能精确复现的现有终稿补建引文对照表，不写稿或题录")
    parser.add_argument("--reviewed-source", action="append", default=[], metavar="P001-s2",
                        help="复核过的变更原段，可重复指定；不能与补表同用")
    parser.add_argument("--verify-doi", action="store_true", help="联网通过 DOI Handle API + Crossref 核验已引用文献 DOI 注册与元数据一致性")
    parser.add_argument("--verify-report", default=None, help="可选：将 --verify-doi 核验结果写入 JSON 报告路径")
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

    out_path = (root / args.output).resolve()
    final = out_path.is_relative_to((root / "07_final").resolve())
    mapped = final and out_path.suffix.lower() == ".md"
    if args.map_only and (not mapped or not out_path.is_file() or args.verify_doi):
        parser.error("--map-only 仅用于 07_final/ 下已存在的 Markdown 终稿，不能同时核验 DOI")
    if args.reviewed_source and (not mapped or args.map_only):
        parser.error("--reviewed-source 只适用于正式 Markdown 出稿，不能用于补表")
    text = in_path.read_text(encoding="utf-8-sig")

    gaps = GAP_RE.findall(text)
    if gaps and (final or not args.allow_gap):
        print(f"ERROR: 检测到 {len(gaps)} 处未解决的 [MATERIAL GAP] 标记，已拦截渲染：", file=sys.stderr)
        for g in gaps:
            print(f"  - {g}", file=sys.stderr)
        return 2

    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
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

    # Isolated Python (-I) does not put sibling scripts on the import path.
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    from paper_check import check_manuscript

    locations = {}
    if final:
        try:
            if check_manuscript(root, text, raw_papers, locations):
                return 1
        except (OSError, ValueError, TypeError) as exc:
            print(f"ERROR: 无法核对原文：{exc}", file=sys.stderr)
            return 2
        incomplete = [pid for pid in cited_order if papers[pid].get("authors") == "待补全"
                      or papers[pid].get("title") == f"待补全 ({pid})"]
        if incomplete:
            print(f"ERROR: 请先在 meta.json 补全以下题录的作者或标题：{', '.join(incomplete)}", file=sys.stderr)
            return 2
        missing = [name for name in ("writing_review.md", "audit_report.md")
                   if not (root / "06_draft" / name).is_file()]
        if missing:
            print(f"提示：06_draft/ 未见 {'、'.join(missing)}。引用渲染不代表已完成整稿审稿和事实核查。")

    id_to_num = {pid: idx + 1 for idx, pid in enumerate(cited_order)}
    if args.style == "numeric":
        labels = {p: str(n) for p, n in id_to_num.items()}
    else:
        try:
            labels, display_years, sorted_pids = author_year(cited_order, papers)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    occurrences = []
    delta = 0

    def replace_cluster(match: re.Match) -> str:
        nonlocal delta
        pids: list[str] = []
        keys = []
        for m in SINGLE_ID_RE.finditer(match.group(0)):
            pid = normalize_id(m.group(1))
            if pid not in pids:
                pids.append(pid)
            keys.append(m[0])
        if args.style == "numeric":
            pids.sort(key=id_to_num.get)
            label = "[" + ", ".join(labels[p] for p in pids) + "]"
        else:
            label = "(" + "; ".join(labels[p] for p in pids) + ")"
        if mapped:
            keys.sort(key=lambda k: pids.index(k.split("-", 1)[0]))
            occurrences.append((match.start() + delta, label, keys))
            delta += len(label) - len(match[0])
        return label

    rendered_body = CLUSTER_RE.sub(replace_cluster, text).rstrip()
    if mapped and (not occurrences or any(key not in locations for _, _, keys in occurrences for key in keys)):
        print("ERROR: 有正式引文未绑定唯一原文段落，停止写入。", file=sys.stderr)
        return 1

    ref_heading = args.ref_heading or ("## 参考文献" if args.style == "numeric" else "## References")
    ref_lines: list[str] = ["", "", ref_heading, ""]
    if args.style == "numeric":
        for pid in cited_order:
            num = id_to_num[pid]
            ref_lines.append(f"[{num}] {format_reference_entry(pid, papers[pid])}")
    else:
        for pid in sorted_pids:
            ref_lines.append(f"- {format_reference_entry(pid, papers[pid], display_years[pid])}")

    final_text = rendered_body + "\n".join(ref_lines) + "\n"
    if mapped:
        import citation_map

        content = final_text.replace("\n", os.linesep).encode("utf-8")
        if args.map_only:
            content = out_path.read_bytes()
            if content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n") != final_text:
                print("ERROR: 指定合稿不能精确复现该终稿，未写入对照表。请核对版本和引用风格。", file=sys.stderr)
                return 2
        data = citation_map.build(root, in_path, out_path, content, args.style, labels, occurrences, locations)
        try:
            citation_map.check_baseline(root, out_path, data, args.map_only, set(args.reviewed_source))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if args.map_only:
            citation_map.save(root, out_path, content, data, map_only=True)
            return 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # EMA and other editors can change the rendered copy independently of merged.md.
    if final and out_path.is_file() and out_path.read_text(encoding="utf-8-sig") != final_text:
        backup = root / "06_draft/_history" / f"{out_path.name}.{time.time_ns()}.bak"
        backup.parent.mkdir(parents=True, exist_ok=True)
        with backup.open("xb") as f:
            f.write(out_path.read_bytes())
        print(f"已保留原稿：{backup}")
    if mapped:
        citation_map.save(root, out_path, content, data)
    else:
        out_path.write_text(final_text, encoding="utf-8")

    uncited = [pid for pid in sorted(papers.keys()) if pid not in id_to_num]
    unexplained: list[str] = []

    if not args.no_update_meta:
        changed = False
        full_draft = final and in_path.resolve() == (root / "06_draft/merged.md").resolve()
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
                # Only the full manuscript can retire a previous automatic citation.
                removed = full_draft and rec.get("usage_status") == "cited"
                if removed:
                    del rec["usage_status"]
                    changed = True
                was_active = (
                    removed or str(rec.get("screen_status") or "").lower() == "included"
                    or bool(rec.get("md_file"))
                    or (root / "03_cards" / f"{norm_k}.md").exists()
                )
                if was_active and not str(rec.get("usage_status") or "").strip():
                    unexplained.append(norm_k)

        if changed:
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            import render_catalog as rcat  # noqa: E402

            cat_path, _ = rcat.render_catalog_html(root, meta)
            print(f"  - 已同步刷新总目录：{cat_path}")
        except Exception as e:
            print(f"[warn] 刷新参考文献总目录失败：{e}", file=sys.stderr)

    print(f"引用渲染成功：{out_path}")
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

    if args.verify_doi:
        print("正在联网核验已引用文献 DOI 注册与 Crossref 元数据（仅验证注册与元数据，不证明论断支持）...")
        vrep = verify_cited_dois(cited_order, papers)
        print(
            f"  - DOI 核验结果：已核验 {vrep['checked']} 篇 | 已注册 {len(vrep['registered'])} | "
            f"未注册(missing) {len(vrep['missing'])} | 网络未定(inconclusive) {len(vrep['inconclusive'])} | "
            f"元数据疑似不符 {len(vrep['mismatches'])} | 无 DOI 须人工核验 {len(vrep['no_doi'])}"
        )
        for item in vrep["missing"]:
            print(f"  [MISSING DOI] {item['pid']}: {item['doi']}", file=sys.stderr)
        for item in vrep["mismatches"]:
            print(
                f"  [MISMATCH] {item['pid']} ({item['doi']}): local=({item['local_year']}) {item['local_title'][:50]} "
                f"vs Crossref=({item['crossref_year']}) {item['crossref_title'][:50]}",
                file=sys.stderr,
            )
        if args.verify_report:
            rp = Path(args.verify_report)
            if not rp.is_absolute():
                rp = (root / rp).resolve()
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps(vrep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"  - 核验报告已写入：{rp}")
        if vrep["missing"]:
            return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
