"""Advisory first-use and bilingual abstract checks for Markdown manuscripts."""
from __future__ import annotations

import re
from collections import Counter


HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
ABSTRACT = re.compile(r"(?:中文)?摘\s*要|(?:English\s+)?Abstract", re.I)
END = re.compile(r"参考文献|References|Bibliography", re.I)
ACRONYM = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{2,10})s?(?![A-Za-z0-9_])")
SKIP = re.compile(r"`[^`]+`|https?://\S+|\\[a-zA-Z]+\{[^}]*\}|\[[^\]]+\]\([^)]*\)|"
                  r"\[(?:P\d{3,}|\d)[^]]*\]|\([^()\n]*,\s*\d{4}[a-z]?\)")
SIGNAL = re.compile(r"(?<![A-Za-z0-9_.])[nN]\s*[=＝]\s*\d+(?!\d|[.,]\d)|(?<![\d.])\d+(?:\.\d+)?\s*[%％]")


def sections(text: str):
    """Yield prose lines. A structured abstract can have lower-level headings."""
    scope, depth, fence = "正文", 0, ""
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if fence:
            if line.startswith(fence):
                fence = ""
            continue
        if line.startswith(("```", "~~~")):
            fence = line[:3]
            continue
        if not line:
            continue
        head = HEAD.fullmatch(line)
        title = (head[2] if head else line).strip("* ：:")
        if END.fullmatch(title):
            break
        if ABSTRACT.fullmatch(title):
            scope = "中文摘要" if "摘" in title else "英文摘要"
            depth = len(head[1]) if head else 6
        elif head:
            if len(head[1]) <= depth:
                scope, depth = "正文", 0
        elif re.match(r"^(?:关键词|Keywords?)\s*[:：]", line, re.I):
            scope, depth = "正文", 0
        elif not line.startswith(("|", "![", "<!--")):
            yield scope, number, SKIP.sub(" ", line)


def introduced(line: str, hit: re.Match) -> bool:
    left, right = line[:hit.start()], line[hit.end():]
    # A pair of brackets alone, or a parenthesized number, is not a definition.
    if re.match(r"\s*[)）]", right):
        return bool(re.search(r"(?:[\u3400-\u9fff]{2,}|[A-Za-z]{3,})\s*[(（]\s*$", left))
    return bool(re.match(r"\s*[（(](?:[\u3400-\u9fff]{2,}|[A-Za-z]{2,}\s+[A-Za-z])", right))


def inspect(text: str, allowed: list[str]) -> int:
    ignored = set(allowed)
    seen, coverage, values = set(), set(), {"中文摘要": Counter(), "英文摘要": Counter()}
    notes = []
    for scope, number, line in sections(text):
        if not line.strip():
            continue
        coverage.add(scope)
        if scope in values:
            for match in SIGNAL.finditer(line):
                key = re.sub(r"\s+", "", match[0]).replace("％", "%").replace("＝", "=").lower()
                values[scope][key] += 1
        for hit in ACRONYM.finditer(line):
            token = hit[1]
            if token in ignored or (scope, token) in seen:
                continue
            seen.add((scope, token))
            if not introduced(line, hit):
                notes.append(f"{scope} L{number} {token} 首次出现处未识别到括号定义，请核对刊规。")
    if not coverage:
        raise ValueError("未找到可检查的 Markdown 段落")
    print("扫描到的段落范围：" + "、".join(sorted(coverage)) + "；只提示全大写缩写和双语摘要中的 n=、百分数。")
    if values.keys() <= coverage:
        for left, right in [("中文摘要", "英文摘要"), ("英文摘要", "中文摘要")]:
            extra = values[left] - values[right]
            if extra:
                notes.append(f"{left}比{right}多出现：" + "、".join(f"{k} × {v}" for k, v in extra.items()))
    else:
        print("未同时识别两版摘要，未做跨语言数值比对。")
    for note in notes:
        print("REVIEW", note)
    return 3 if notes else 0
