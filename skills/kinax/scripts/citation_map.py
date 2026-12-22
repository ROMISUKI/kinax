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


def map_base(root: Path, output: Path) -> Path:
    relative = output.relative_to(root / "07_final")
    directory = root / "06_draft/citation_maps"
    base = directory / relative
    if output.suffix.lower() != ".md" or not base.resolve().is_relative_to(directory):
        raise ValueError("终稿必须是本课题 07_final/ 下的 Markdown，引文表须保存在课题内")
    return base


def previous(root: Path, output: Path) -> dict | None:
    path = map_base(root, output).with_suffix(".json")
    if not path.exists():
        return None
    if path.is_symlink():
        raise ValueError("不能读取链接到其他位置的引文表")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or data.get("schema") != "kinax.citations.v1"
            or data.get("document") != output.relative_to(root).as_posix()
            or not re.fullmatch(r"[0-9a-f]{64}", str(data.get("sha256")))
            or not isinstance(data.get("locations"), dict)
            or not isinstance(data.get("citations"), list) or not data["citations"]):
        raise ValueError(f"旧引文表与稿件不匹配，请核对：{path}")
    for row in data["citations"]:
        if (not isinstance(row, dict) or not isinstance(row.get("keys"), list) or not row["keys"]
                or not isinstance(row.get("line"), int)):
            raise ValueError("引文表缺失引用位置或锚点")
        for key in row["keys"]:
            if not isinstance(key, str) or not re.fullmatch(r"P\d{3,}(?:(?:-p\d+)?-s\d+)?", key):
                raise ValueError("引文表中的键无效")
            if "-s" in key and not isinstance(data["locations"].get(key), dict):
                raise ValueError(f"引文表缺少原段位置：{key}")
    for key, loc in data["locations"].items():
        if not isinstance(loc, dict) or ("sha256" in loc and not re.fullmatch(r"[0-9a-f]{64}", str(loc["sha256"]))):
            raise ValueError(f"原段版本字段无效：{key}")
    return data


def check_baseline(root: Path, output: Path, data: dict, map_only: bool, reviewed: set[str]) -> None:
    """A recovery may observe today's text, but cannot certify it as yesterday's evidence."""
    old = previous(root, output)
    prior = old["locations"] if old else {}
    if map_only and old and old["sha256"] == data["sha256"] and old["citations"] != data["citations"]:
        raise ValueError("终稿文字相同，但本次锚点绑定与旧表不同。请核对原合稿，补表不能替换证据。")
    changed = set()
    for key, loc in data["locations"].items():
        saved = prior.get(key, {})
        if saved.get("sha256") and saved["sha256"] != loc["sha256"]:
            changed.add(key)
        if map_only and (not old or not saved.get("sha256") or saved.get("recovered") or old["sha256"] != data["sha256"]):
            loc["recovered"] = True
    if changed - reviewed:
        keys = "、".join(sorted(changed - reviewed))
        raise ValueError(f"原段内容已变：{keys}。旧表已保留。回读受影响的每处引用后，正式渲染时逐项指定 --reviewed-source 锚点。")
    if reviewed - changed:
        raise ValueError("复核参数与实际变动不符：" + "、".join(sorted(reviewed - changed)))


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
                if loc.get("recovered"):
                    tag += ' <span>补表时记录，出稿版本未知</span>'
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
            '行列从 1 开始，列按 UTF-16 计。行号为建表时的段末位置。此表为静态快照，点引文可在 EMA 核对当前原段。</p>' +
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
    base = map_base(root, output)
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
