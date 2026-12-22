"""Read-only checks on UTF-8 manuscripts. No network, model calls or manuscript writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path


GAP = re.compile(
    r"\[+\s*(?:MATERIAL\s+GAP|EVIDENCE\b|CITATION\s+NEEDED|待补充(?:具体)?(?:数据|引文|出处|来源)|待核实)",
    re.I,
)
ANCHOR = r"P\d{3,}(?:-p\d+)?-s\d+"
CLUSTER = re.compile(rf"\[\s*{ANCHOR}(?:\s*[,;]\s*{ANCHOR})*\s*\]")
CANDIDATE = re.compile(r"[\[【［]\s*[Pp](?=\s*(?:\d|[Xx]{2}))[^\[\]【】［］\n]*(?:[\]】］]|$)")
SOURCE_TAG = re.compile(rf"\[({ANCHOR})\][ \t]*$")
LOOSE_ID = re.compile(r"(?<![A-Za-z0-9_])([Pp]\d{3,})((?:-p\d+)?(?:-s\d+)?)(?![A-Za-z0-9_])")
NUMBERED = re.compile(r"(?<![!\\])\[\s*[1-9]\d*(?:\s*[,，;；、–—-]\s*[1-9]\d*)*\s*\](?!\(|:)")
INTERVAL = re.compile(r"(?:\bCI|\bIQR|置信区间|四分位距|可信区间)\s*[:：=]?\s*$", re.I)

# Match whole references and quantities first, so a page or citation key cannot
# be mistaken for a measurement. Preserve case for units and LaTeX keys.
REFERENCE = (
    r"\[\s*[Pp]\d+[^\]\n]*\]"
    r"|\[\s*\d+(?:\s*[,;，、\-–—]\s*\d+)*\s*\]"
    r"|\\(?:[A-Za-z]*cite[A-Za-z]*|ref|eqref)\*?(?:\[[^\]\n]*\])*\{[^}\n]+\}"
    r"|(?<!\d)\d{4}[a-z]{1,2}(?=\s*[,;.)），；])"
)
UNIT = (
    r"(?:%|％|‰|百分点|例|天|周|个月|年|小时|分钟|秒|岁|°[CF]|℃|mmHg|bpm|IU"
    r"|(?:[kcmµμunpf]?)(?:mol|Eq|g|m|L|l|s|U|Hz)(?:[²³]|[23])?"
    r"|min|h|days?|weeks?|months?|years?)"
)
QUANTITY = (
    r"(?:(?:<=|>=|!=|[<>=≤≥≠≈]|\\(?:leq?|geq?)\b)\s*)?"
    r"[+±−-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[Ee][+−-]?\d+)?"
    rf"(?:\s*{UNIT}(?:\s*/\s*{UNIT})*(?![a-zA-Z]))?"
)
EFFECT = r"(?<![A-Za-z])(?:a?OR|a?HR|a?RR|RD|SMD|MD|CI|AUC|SE|SD|IQR|[PpNn](?=\s*[<>=≤≥]))(?![A-Za-z])"
PROTECTED = re.compile(rf"(?P<cite>{REFERENCE})|(?P<value>{QUANTITY})|(?P<stat>{EFFECT})")

# Cues are review prompts, never conclusions about meaning. Keep a separate
# trace so that a wording-only change cannot be reported as a numerical error.
CUE = re.compile(
    r"(?P<negative>未(?!来)|并非|没有|无|不(?:能|再|显著|存在|支持|是|足)|否认|\b(?:no|not|never|without|neither|non[- ]significant)\b)"
    r"|(?P<tentative>可能|或许|推测|提示|拟(?:于|对|进行|评价)|\b(?:may|might|could|possibly|suggests?|suggested|planned)\b)"
    r"|(?P<association>相关|关联|有关|\b(?:associat(?:ed|ion)|correlat(?:ed|ion))\b)"
    r"|(?P<causal>导致|引起|引发|造成|证实|证明|\b(?:caus(?:e[ds]?|al)|leads? to|led to|proves?|prevents?)\b)"
    r"|(?P<up>升高|增加|上升|高于|\b(?:increased?|greater|higher)\b)"
    r"|(?P<down>降低|减少|下降|低于|\b(?:decreased?|reduced?|lower)\b)"
    r"|(?P<control>对照组|安慰剂组|\b(?:control|placebo)\s+(?:arm|group)\b)"
    r"|(?P<treated>干预组|治疗组|试验组|\b(?:intervention|treatment|treated)\s+(?:arm|group)\b)",
    re.I,
)


def read(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(f"空文件：{path}")
    return text


def gaps(text: str) -> list[str]:
    return [f"L{i} 未解决的标记：{m[0]}" for i, line in enumerate(text.splitlines(), 1)
            if (m := GAP.search(line))]


def trace(text: str, pattern: re.Pattern) -> list[tuple[str, int]]:
    tokens = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in pattern.finditer(line):
            if pattern is CUE:
                value = m.lastgroup
            elif m.lastgroup == "cite" and m[0].startswith("\\"):
                value = m[0]
            else:
                value = re.sub(r"\s+", "", m[0]).replace("％", "%")
            tokens.append((value, i))
    return tokens


def changes(before: str, after: str, pattern: re.Pattern) -> tuple[list[str], list[str]]:
    old, new = trace(before, pattern), trace(after, pattern)
    a, b = Counter(t for t, _ in old), Counter(t for t, _ in new)
    differences = []
    for label, entries, delta in (("原稿中减少或消失的项", old, a - b), ("新稿中增加的项", new, b - a)):
        for token, lineno in entries:
            if token in delta:
                differences.append(f"{label}：{token!r} × {delta.pop(token)}（首见 L{lineno}）")
    order = []
    if a == b:
        for (x, i), (y, j) in zip(old, new):
            if x != y:
                order.append(f"次序变化：原稿 L{i} {x!r} → 新稿 L{j} {y!r}；核对归属及上下文")
                break
    return differences, order


def compare(before: str, after: str) -> int:
    altered, order = changes(before, after, PROTECTED)
    cues, cue_order = changes(before, after, CUE)
    blocks = gaps(after) + altered
    review = order + [f"措辞线索 {item}" for item in cues + cue_order]
    for item in blocks:
        print("BLOCK", item)
    for item in review:
        print("REVIEW", item)
    if not blocks and not review:
        print("OK 未检出受检项变化；仍须核对术语、归属、限定和原意。")
    return 1 if blocks else 3 if review else 0


def source_tags(root: Path, pid: str, info: dict, locations: dict | None = None) -> Counter:
    folder = (root / "02_clean_md").resolve()
    path = Path(info.get("md_file") or f"{pid}.md")
    if not info.get("md_file") and not (folder / path).exists():
        matches = [p for p in folder.glob(f"{pid}*.md") if re.match(rf"{pid}(?!\d)", p.name, re.I)]
        if len(matches) != 1:
            raise ValueError(f"{pid} 找到 {len(matches)} 个候选原文，请核对 meta.json 的 md_file")
        path = matches[0]
    if not path.is_absolute():
        path = (folder if path.parent == Path(".") else root) / path
    path = path.resolve()
    if not path.is_relative_to(folder) or path.suffix.lower() != ".md":
        raise ValueError(f"{pid} 的 md_file 不在 02_clean_md/ 或非 Markdown")
    text = read(path)
    counts = Counter()
    # Mirror EMA's Source(): blank line or preceding tag starts a new passage.
    # Hash the text shown to the reader, not the line number or tag.
    lines = text.split("\n")
    empty = set()
    start = 0
    for line, raw in enumerate(lines, 1):
        match = SOURCE_TAG.search(raw)
        if not match:
            if not raw.strip(" \t"):
                start = line
            continue
        tag = match[1]
        passage = "\n".join(lines[start:line-1] + [raw[:match.start()]]).strip()
        start = line
        if tag.split("-", 1)[0] != pid:
            continue
        counts[tag] += 1
        if not passage:
            empty.add(tag)
        if locations is not None:
            if counts[tag] == 1 and passage:
                locations[tag] = {"file": path.relative_to(root).as_posix(), "line": line,
                                  "sha256": hashlib.sha256(passage.encode("utf-8")).hexdigest()}
            else:
                locations.pop(tag, None)
    for tag in empty:
        if counts[tag] == 1:
            counts[tag] = 0
    return counts


def full_author(info: dict) -> str:
    # A semicolon separates authors in RIS imports. A comma may separate surname and initials.
    names = [s.strip() for s in (info.get("authors") or "").split(";") if s.strip()]
    if len(names) < 3:
        return " & ".join(names)
    return ", ".join(names[:-1]) + ", & " + names[-1]


def format_apa_inline(pid: str, info: dict) -> str:
    short_author = (info.get("short_author") or info.get("authors") or pid).strip()
    if ";" in short_author and info.get("authors"):
        short_author = full_author(info)
    elif "," in short_author and "et al." not in short_author:
        short_author = short_author.split(",")[0].strip()
    year = str(info.get("year") or "n.d.").strip()
    return f"{short_author}, {year}"


def unbound_references(text: str, papers: dict) -> list[str]:
    """Find references that would bypass the renderer, even if the same paper is cited correctly elsewhere."""
    names = set()
    for pid, info in papers.items():
        if isinstance(info, dict):
            names.add(format_apa_inline(pid, info).casefold())
            if info.get("authors"):
                names.add(f"{full_author(info)}, {info.get('year') or 'n.d.'}".casefold())
    errors = []
    for i, line in enumerate(text.splitlines(), 1):
        # Validate bracketed KINAX keys separately. Ignore Markdown link destinations.
        rest = CANDIDATE.sub(" ", re.sub(r"\]\([^()\n]*\)", "]()", line))
        stray = []
        for m in LOOSE_ID.finditer(rest):
            if m[2] or m[1].upper() in papers or m[1].upper().startswith("P0") or rest[:m.start()].endswith("`"):
                stray.append(m[0])
        for m in NUMBERED.finditer(rest):
            # Outside the possible bibliography range a bracketed count need not be a citation.
            if not INTERVAL.search(rest[:m.start()]) and any(
                    int(n) <= len(papers) for n in re.findall(r"\d+", m[0]) if len(n) <= 9):
                stray.append(m[0])
        for m in re.finditer(r"\(([^()\n]+)\)", rest):
            parts = (item.strip().casefold() for item in m[1].split(";"))
            if any(s in names or re.sub(r"(?<=\d{4})[a-z]+$", "", s) in names for s in parts):
                stray.append(m[0])
        if stray:
            errors.append(f"L{i} 引用未绑定段落：{'、'.join(stray)}。请回读原文，逐处改用 [P001-s2] 等完整锚点。")
    return errors


def anchors(root: Path, draft: Path) -> int:
    text = read(root / draft)
    papers = json.loads(read(root / "meta.json"))["papers"]
    return check_manuscript(root, text, papers)


def check_sources(root: Path, output: Path) -> int:
    """Read current evidence without changing a saved map or assuming the draft still exists."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import citation_map

    output = (root / output).resolve()
    data = citation_map.previous(root, output)
    if not data:
        raise ValueError("找不到对应的引文对照表")
    if data.get("sha256") != hashlib.sha256(output.read_bytes()).hexdigest():
        print("BLOCK 终稿已变化，不能使用旧引文位置")
        return 1
    papers = json.loads(read(root / "meta.json"))["papers"]
    cited_at = {}
    for n, row in enumerate(data["citations"], 1):
        for key in row["keys"]:
            cited_at.setdefault(key, []).append(f"#{n} L{row['line']}")
    current = {}
    failed = {}
    for pid in sorted({key.split("-")[0] for key in cited_at if "-s" in key}):
        if not re.fullmatch(r"P\d{3,}", pid) or not isinstance(papers.get(pid), dict):
            failed[pid] = "题录缺失"
            continue
        try:
            source_tags(root, pid, papers[pid], current)
        except (OSError, ValueError) as exc:
            failed[pid] = str(exc)
    blocked = unknown = 0
    for key, places in cited_at.items():
        previous = data["locations"].get(key, {})
        error = failed.get(key.split("-")[0])
        if not error and "-s" in key:
            if key not in current:
                error = "原段缺失或重复"
            elif previous.get("sha256") and previous["sha256"] != current[key]["sha256"]:
                error = "原段内容已变"
        if error:
            print(f"BLOCK {key} {error}：{', '.join(places)}")
            blocked += 1
        elif not previous.get("sha256") or previous.get("recovered"):
            unknown += 1
    if unknown:
        print(f"REVIEW {unknown} 个来源缺少出稿时的原段版本；补表只能从补表时起比对。")
    print(f"核对 {len(cited_at)} 个来源，{blocked} 个异常；版本一致不代表论断成立。")
    return 1 if blocked else 3 if unknown else 0


def check_manuscript(root: Path, text: str, papers: dict, locations: dict | None = None) -> int:
    if not isinstance(papers, dict):
        raise ValueError("meta.json 的 papers 应为对象")
    errors = unbound_references(text, papers)
    if errors:
        for item in errors:
            print("BLOCK", item)
        return 1
    return check_anchors(root, text, papers, locations)


def check_anchors(root: Path, text: str, papers: dict, locations: dict | None = None) -> int:
    if not isinstance(papers, dict):
        raise ValueError("meta.json 的 papers 应为对象")
    errors = gaps(text)
    sources = {}
    count = 0
    for i, line in enumerate(text.splitlines(), 1):
        for match in CANDIDATE.finditer(line):
            if not CLUSTER.fullmatch(match[0]):
                errors.append(f"L{i} 锚点格式错误或缺段号：{match[0][:100]}")
                continue
            for tag in re.findall(ANCHOR, match[0]):
                count += 1
                pid = tag.split("-", 1)[0]
                if not isinstance(papers.get(pid), dict):
                    errors.append(f"L{i} 未登记：{pid}")
                    continue
                if pid not in sources:
                    sources[pid] = source_tags(root, pid, papers[pid], locations)
                hits = sources[pid][tag]
                if hits != 1:
                    errors.append(f"L{i} [{tag}] 对应原文段末标记 {hits} 处，应为 1 处且有正文")
    if not count:
        errors.append("未检测到任何完整的段落锚点")
    for item in errors:
        print("BLOCK", item)
    if errors:
        return 1
    print(f"OK {count} 处锚点、{len(sources)} 篇原文可定位；论断支持度须另行回源。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="学术稿离线只读检查。0 未检出问题；1 阻断；2 输入错误；3 需复核。")
    sub = parser.add_subparsers(dest="command", required=True)
    diff = sub.add_parser("compare", help="比较纯润色前后的数字、统计量、引文、次序和措辞线索")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    check = sub.add_parser("anchors", help="核验合稿中的本机段落锚点、原文和未决标记")
    check.add_argument("topic", type=Path)
    check.add_argument("--input", type=Path, default=Path("06_draft/merged.md"))
    sources = sub.add_parser("sources", help="对照终稿引文表，列出原段变化涉及的引用位置")
    sources.add_argument("topic", type=Path)
    sources.add_argument("--output", type=Path, default=Path("07_final/final.md"))
    submit = sub.add_parser("submission", help="投稿提示：分区核对缩写首现及双语摘要的 n= 和百分数")
    submit.add_argument("file", type=Path)
    submit.add_argument("--allow", action="append", default=[], help="该刊允许省略定义的缩写，可重复")
    args = parser.parse_args()
    try:
        if args.command == "compare":
            if args.before.resolve() == args.after.resolve():
                raise ValueError("请提供两个独立快照，不能用同一路径自比")
            return compare(read(args.before), read(args.after))
        if args.command == "sources":
            return check_sources(args.topic.resolve(), args.output)
        if args.command == "submission":
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import submission_check
            return submission_check.inspect(read(args.file), args.allow)
        return anchors(args.topic.resolve(), args.input)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
