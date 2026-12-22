"""Bind individual rendered citations to their original keys. Never infer a paragraph."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import quote


def build(root: Path, draft: Path, output: Path, content: bytes, style: str, labels: dict,
          occurrences: list[tuple[int, str, list[str]]], locations: dict) -> dict:
    """Positions supplied by the renderer are Python offsets in BOM-free LF text."""
    text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    rows, sources = [], {}
    end, line = 0, 1
    for start, label, keys in occurrences:
        if start < end or not keys or "\n" in label or not text.startswith(label, start):
            raise ValueError(f"引用位置与终稿不符：{label} @ {start}")
        line += text.count("\n", end, start)
        prefix = text[text.rfind("\n", 0, start) + 1:start]
        # WebView2 and .NET use UTF-16 code units, including for astral characters.
        column = len(prefix.encode("utf-16-le")) // 2 + 1
        ids = list(dict.fromkeys(k.split("-", 1)[0] for k in keys))
        if any(pid not in labels for pid in ids):
            raise ValueError(f"引文缺少文献编号：{label}")
        parts = [labels[pid] for pid in ids]
        expected = "[" + ", ".join(parts) + "]" if style == "numeric" else "(" + "; ".join(parts) + ")"
        if expected != label:
            raise ValueError(f"引文与文献顺序不符：{label} / {expected}")
        for key in keys:
            if re.fullmatch(r"P\d{3,}", key):
                continue  # Explicit paper-only mention in a converted legacy manuscript.
            if key not in locations:
                raise ValueError(f"找不到唯一原文位置：{key}")
            sources[key] = locations[key]
        rows.append({"line": line, "column": column, "label": label, "keys": keys})
        end = start + len(label)
    return {
        "schema": "kinax.citations.v1", "document": output.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(content).hexdigest(), "style": style,
        "draft": draft.relative_to(root).as_posix() if draft.is_relative_to(root) else draft.name,
        "papers": labels, "locations": sources, "citations": rows,
    }


def table(data: dict, text: str, depth: int) -> str:
    """Portable, offline reading copy. All manuscript data is escaped, never executable."""
    lines = text.split("\n")
    rows = []
    full = partial = 0
    for n, row in enumerate(data["citations"], 1):
        line, col, label = row["line"], row["column"], row["label"]
        s = lines[line - 1]
        start = len(s.encode("utf-16-le")[:2 * (col - 1)].decode("utf-16-le"))
        end = start + len(label)
        snippet = (("…" if start > 88 else "") + escape(s[max(0, start-88):start])
                   + "<mark>" + escape(label) + "</mark>" + escape(s[end:end+38])
                   + ("…" if end + 38 < len(s) else ""))
        refs = []
        anchored = 0
        for key in row["keys"]:
            pid = key.split("-", 1)[0]
            name = data["papers"][pid]
            name = f"[{name}]" if data["style"] == "numeric" else name
            tag = f'<b>{escape(name)}</b> <code>{escape(key)}</code>'
            loc = data["locations"].get(key)
            if loc:
                anchored += 1
                path = "../" * depth + quote(loc["file"])
                tag += f' <a href="{path}" title="{escape(loc["file"])}">原文第 {loc["line"]} 行</a>'
            else:
                tag += ' <span>仅文献</span>'
            refs.append(f"<div>{tag}</div>")
        level = "full" if anchored == len(refs) else "partial" if anchored else "paper"
        full += level == "full"
        partial += level == "partial"
        rows.append(f'<tr id="c{n}" data-level="{level}"><td>#{n}<small>第 {line} 行 · {col} 列</small>'
                    f'</td><td>{snippet}</td><td>{"".join(refs)}</td></tr>')
    total = len(rows)
    return ("""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>引文对照表 · """ + escape(data["document"]) + """</title>
<style>
body{margin:0 auto;padding:3vw;max-width:1240px;background:#fafaf7;color:#253732;font:16px/1.65 system-ui,sans-serif}
h1{font-size:26px;margin:4px 0}p,small{color:#52655e;margin:4px 0 16px}small{display:block;white-space:nowrap}
input,select{padding:9px 12px;border:1px solid #afbeb6;border-radius:6px;font:inherit;max-width:100%;background:white}
input{width:22em;box-sizing:border-box}table{border-collapse:collapse;width:100%;margin-top:18px;text-align:left}
th{background:#194e43;color:white;position:sticky;top:0;font-weight:500}
td,th{padding:12px;vertical-align:top;border-bottom:1px solid #d7e2da}td:nth-child(2){overflow-wrap:anywhere}
td:last-child{min-width:26%}td div{white-space:nowrap}tr:nth-child(even){background:#f0f4f0}
code,b,a{color:#166351}mark{background:#fae5ad;padding:1px 3px}span{color:#905315}a,span,small{font-size:13px}
@media print{input,select,output{display:none}th{position:static;color:black}tr{break-inside:avoid}}
</style><body>
<h1>引文对照表</h1>""" +
            f'<p>{escape(data["document"])} · 合稿 {escape(data["draft"])} · 版本 {data["sha256"][:12]}</p>'
            f'<p>共 {total} 处 · 全部有段落 {full} · 部分有段落 {partial} · 仅文献 {total-full-partial}。'
            '行列从 1 开始，列按 UTF-16 计。原文行号指段末锚点，点击可打开原文文件。</p>' +
            """
<input type="search" placeholder="搜索引文、锚点或原句" aria-label="搜索引文">
<select aria-label="定位范围"><option value="">全部引文</option><option value="full">全部有段落</option>
<option value="partial">部分有段落</option><option value="paper">仅文献</option></select> <output></output>
<table><thead><tr><th>终稿位置</th><th>正文摘录</th><th>引文与原文锚点</th></tr></thead><tbody>
""" + "\n".join(rows) + """
</tbody></table><script>
const query=document.querySelector('input'), scope=document.querySelector('select');
const rows=Array.from(document.querySelectorAll('tbody tr'),tr=>[tr,tr.textContent.toLowerCase()]);
function filter(){
  const term=query.value.trim().toLowerCase();
  let count=0;
  for(const [tr,text] of rows){
    tr.hidden=Boolean(scope.value && scope.value!==tr.dataset.level)||!text.includes(term);
    if(!tr.hidden)count++;
  }
  document.querySelector('output').textContent=`显示 ${count} 处`;
}
query.oninput=scope.onchange=filter;filter();
</script></body></html>
""")


def save(root: Path, output: Path, content: bytes, data: dict, *, map_only: bool = False) -> None:
    relative = output.relative_to(root / "07_final")
    base = root / "06_draft/citation_maps" / relative
    if not base.resolve().is_relative_to(root / "06_draft/citation_maps"):
        raise ValueError("引文对照表目录必须在本课题内")
    text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    artifacts = {
        base.with_suffix(".html"): table(data, text, len(relative.parts) + 1).encode(),
        base.with_suffix(".json"): (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode(),
    }
    if not map_only:
        artifacts[output] = content
    staged = {}
    try:
        for path, payload in artifacts.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                staged[path] = Path(f.name)
                f.write(payload)
        if map_only and output.read_bytes() != content:
            raise ValueError("终稿已变化，未写入对照表")
        for path, temp in staged.items():
            os.replace(temp, path)
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
    print(f"引文对照表：{base.with_suffix('.html')}（{len(data['citations'])} 处；EMA 读取同名 JSON）")
