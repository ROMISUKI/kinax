#!/usr/bin/env python3
"""Convert PDF papers to clean, image-preserving Markdown via MinerU v4 Cloud API (or local MinerU zip).

Workflow:
  1. Scan --in-dir (or --pdf) for PDFs that do not yet have a corresponding .md in --out-dir.
  2. Upload PDFs via MinerU v4 batch presigned URL API, poll until done, download result zip.
  3. Parse *_content_list.json (fallback: full.md), strip headers/footers/reference lists and
     tiny decorative logos, convert HTML tables to Markdown tables, copy kept figures into
     <out-dir>/images/<stem>/, and emit clean Markdown ready for add_anchors.py.

Pure Python 3.10+ standard library only. Never prints API secrets.
"""

from __future__ import annotations

import argparse
import html as html_lib
import http.client
import json
import os
import re
import ssl
import struct
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

MINERU_API_BASE = "https://mineru.net/api/v4"
USER_AGENT = "ResearchSynthesisMinerU/1.0"

REF_HEADING_RE = re.compile(
    r"^(?:#{1,6}\s*)?(?:\d+(?:\.\d+)*\.?\s*)?"
    r"(?:references|bibliography|works\s+cited|literature\s+cited|参考文献|主要参考文献)\s*[:：]?\s*$",
    re.IGNORECASE,
)

NOISE_BLOCK_TYPES = {
    "header",
    "footer",
    "page_number",
    "page_footnote",
    "aside_text",
    "discarded",
    "index",
}


def load_secret(name: str) -> str:
    """Read secret from env -> Windows HKCU\\Environment -> ~/.config/research-keys.env."""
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


def get_mineru_token() -> str:
    return load_secret("MINERU_API_KEY") or load_secret("MINERU_API_TOKEN")


def get_image_dimensions(img_bytes: bytes) -> tuple[int, int] | None:
    """Parse (width, height) from PNG / JPEG / GIF / WEBP headers using stdlib only."""
    if len(img_bytes) < 24:
        return None
    # PNG
    if img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", img_bytes[16:24])
        return int(w), int(h)
    # GIF
    if img_bytes[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", img_bytes[6:10])
        return int(w), int(h)
    # WEBP
    if img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        chunk = img_bytes[12:16]
        if chunk == b"VP8 " and len(img_bytes) >= 30:
            w, h = struct.unpack("<HH", img_bytes[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L" and len(img_bytes) >= 25:
            b0, b1, b2, b3 = img_bytes[21:25]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
            return w, h
        if chunk == b"VP8X" and len(img_bytes) >= 30:
            w = 1 + int.from_bytes(img_bytes[24:27], "little")
            h = 1 + int.from_bytes(img_bytes[27:30], "little")
            return w, h
    # JPEG
    if img_bytes[:2] == b"\xff\xd8":
        i = 2
        n = len(img_bytes)
        while i + 9 < n:
            if img_bytes[i] != 0xFF:
                i += 1
                continue
            while i < n and img_bytes[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = img_bytes[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack(">H", img_bytes[i : i + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 7 <= n:
                    h, w = struct.unpack(">HH", img_bytes[i + 3 : i + 7])
                    return int(w), int(h)
                break
            if seg_len < 2:
                break
            i += seg_len
    return None


def is_decorative_image(img_bytes: bytes, min_px: int = 120) -> bool:
    """Filter out tiny publisher logos, icons, and thin decorative divider rules."""
    dims = get_image_dimensions(img_bytes)
    if not dims:
        return False
    w, h = dims
    if w <= 0 or h <= 0:
        return True
    if w < min_px and h < min_px:
        return True
    short_side = min(w, h)
    long_side = max(w, h)
    if short_side < 40 and (long_side / max(short_side, 1)) > 10:
        return True
    return False


class SimpleHTMLTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._cur_row = []
        elif t in ("td", "th"):
            self._cur_cell = []
        elif t == "br" and self._cur_cell is not None:
            self._cur_cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._cur_cell is not None:
            txt = re.sub(r"\s+", " ", html_lib.unescape("".join(self._cur_cell))).strip()
            if self._cur_row is not None:
                self._cur_row.append(txt.replace("|", "\\|"))
            self._cur_cell = None
        elif t == "tr" and self._cur_row is not None:
            if any(c for c in self._cur_row):
                self.rows.append(self._cur_row)
            self._cur_row = None

    def handle_data(self, data: str) -> None:
        if self._cur_cell is not None:
            self._cur_cell.append(data)


def html_table_to_md(table_html: str) -> str:
    parser = SimpleHTMLTableParser()
    parser.feed(table_html or "")
    rows = parser.rows
    if not rows:
        return ""
    max_cols = max(len(r) for r in rows)
    norm = [r + [""] * (max_cols - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(norm[0]) + " |",
        "| " + " | ".join(["---"] * max_cols) + " |",
    ]
    for r in norm[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def join_caption(val: Any) -> str:
    if isinstance(val, list):
        return clean_ws(" ".join(str(x) for x in val if x))
    return clean_ws(str(val or ""))


def http_json(
    method: str,
    url: str,
    *,
    token: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 45,
) -> dict[str, Any]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    req.add_unredirected_header("Authorization", f"Bearer {token}")
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"MinerU HTTP {e.code}") from None
    except Exception as e:
        raise RuntimeError(f"MinerU: {type(e).__name__}") from None


def put_file_presigned(upload_url: str, pdf_path: Path, timeout: int = 180) -> None:
    """Upload raw file bytes to presigned OSS URL via http.client WITHOUT auto Content-Type header."""
    data = pdf_path.read_bytes()
    parsed = urllib.parse.urlsplit(upload_url)
    path_q = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    ctx = ssl.create_default_context()
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("MinerU 上传地址必须使用 HTTPS")
    conn = http.client.HTTPSConnection(parsed.hostname, parsed.port, timeout=timeout, context=ctx)
    try:
        conn.request("PUT", path_q, body=data, headers={"Content-Length": str(len(data))})
        resp = conn.getresponse()
        if resp.status not in (200, 201, 204):
            raise RuntimeError(f"Upload HTTP {resp.status}")
    finally:
        conn.close()


def download_binary(url: str, dest: Path, timeout: int = 180) -> None:
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("MinerU 下载地址必须使用 HTTPS")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.read())


def find_zip_member(zf: zipfile.ZipFile, rel_path: str) -> str | None:
    norm = rel_path.replace("\\", "/").lstrip("./")
    names = zf.namelist()
    if norm in names:
        return norm
    suffix = "/" + norm
    for n in names:
        if n.endswith(suffix) or n.endswith("/" + Path(norm).name) or n == Path(norm).name:
            return n
    return None


def image_suffix(member: str) -> str:
    ext = Path(member).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff", ".bmp"}:
        raise ValueError("不支持的图片扩展名")
    return ext


def clean_content_list(
    blocks: list[dict[str, Any]],
    *,
    zf: zipfile.ZipFile,
    stem: str,
    out_dir: Path,
    keep_images: bool,
    min_img_px: int,
    keep_references: bool,
) -> tuple[str, dict[str, int]]:
    md_parts: list[str] = []
    stats = {"kept_imgs": 0, "skipped_imgs": 0, "tables": 0, "dropped_noise": 0, "truncated_refs": 0}
    img_dir = out_dir / "images" / stem
    img_seq = 0
    in_refs = False

    for blk in blocks:
        if not isinstance(blk, dict):
            continue
        btype = str(blk.get("type") or "").lower().strip()
        if btype in NOISE_BLOCK_TYPES:
            stats["dropped_noise"] += 1
            continue

        if btype == "text":
            txt = clean_ws(str(blk.get("text") or ""))
            if not txt:
                continue
            level = blk.get("text_level")
            if not keep_references and REF_HEADING_RE.match(txt):
                in_refs = True
                stats["truncated_refs"] = 1
                break
            if in_refs:
                continue
            if isinstance(level, int) and 1 <= level <= 6:
                md_parts.append(f"{'#' * level} {txt}")
            else:
                md_parts.append(txt)

        elif btype == "equation":
            if in_refs:
                continue
            eq = str(blk.get("text") or "").strip()
            if eq:
                if not eq.startswith("$$"):
                    eq = f"$$\n{eq}\n$$"
                md_parts.append(eq)

        elif btype == "table":
            if in_refs:
                continue
            cap = join_caption(blk.get("table_caption"))
            foot = join_caption(blk.get("table_footnote"))
            tbody = str(blk.get("table_body") or "").strip()
            md_tbl = html_table_to_md(tbody) if "<table" in tbody.lower() or "<tr" in tbody.lower() else tbody
            chunk: list[str] = []
            if cap:
                chunk.append(f"**{cap}**")
            if md_tbl:
                chunk.append(md_tbl)
            elif keep_images and blk.get("img_path"):
                member = find_zip_member(zf, str(blk["img_path"]))
                if member:
                    raw = zf.read(member)
                    img_seq += 1
                    ext = image_suffix(member)
                    img_name = f"table_{img_seq:02d}{ext}"
                    img_dir.mkdir(parents=True, exist_ok=True)
                    (img_dir / img_name).write_bytes(raw)
                    chunk.append(f"![{cap or f'Table {img_seq}'}](images/{stem}/{img_name})")
                    stats["kept_imgs"] += 1
            if foot:
                chunk.append(f"*{foot}*")
            if chunk:
                md_parts.append("\n\n".join(chunk))
                stats["tables"] += 1

        elif btype == "image":
            if in_refs:
                continue
            cap = join_caption(blk.get("image_caption") or blk.get("img_caption"))
            foot = join_caption(blk.get("image_footnote") or blk.get("img_footnote"))
            rel_img = str(blk.get("img_path") or "").strip()

            saved_link = ""
            if keep_images and rel_img:
                member = find_zip_member(zf, rel_img)
                if member:
                    raw = zf.read(member)
                    # Keep if not decorative, or if it explicitly carries a figure caption
                    if is_decorative_image(raw, min_px=min_img_px) and not cap:
                        stats["skipped_imgs"] += 1
                        continue
                    img_seq += 1
                    ext = image_suffix(member)
                    img_name = f"fig_{img_seq:02d}{ext}"
                    img_dir.mkdir(parents=True, exist_ok=True)
                    (img_dir / img_name).write_bytes(raw)
                    alt = cap[:80] if cap else f"Figure {img_seq}"
                    saved_link = f"![{alt}](images/{stem}/{img_name})"
                    stats["kept_imgs"] += 1

            chunk = []
            if saved_link:
                chunk.append(saved_link)
            if cap:
                chunk.append(f"*{cap}*")
            if foot:
                chunk.append(f"*{foot}*")
            if chunk:
                md_parts.append("\n\n".join(chunk))

        else:
            # Generic fallback for other block types (e.g., list / code)
            if in_refs:
                continue
            txt = clean_ws(str(blk.get("text") or ""))
            if txt:
                md_parts.append(txt)

    return "\n\n".join(md_parts).strip() + "\n", stats


def clean_fallback_md(
    md_text: str,
    *,
    zf: zipfile.ZipFile,
    stem: str,
    out_dir: Path,
    keep_images: bool,
    min_img_px: int,
    keep_references: bool,
) -> tuple[str, dict[str, int]]:
    stats = {"kept_imgs": 0, "skipped_imgs": 0, "tables": 0, "dropped_noise": 0, "truncated_refs": 0}
    img_dir = out_dir / "images" / stem
    img_seq = 0

    lines_out: list[str] = []
    for line in md_text.splitlines():
        if not keep_references and REF_HEADING_RE.match(line.strip()):
            stats["truncated_refs"] = 1
            break

        def repl_img(m: re.Match[str]) -> str:
            nonlocal img_seq
            alt, src = m.group(1), m.group(2).strip()
            if not keep_images:
                return ""
            member = find_zip_member(zf, src)
            if not member:
                return alt
            raw = zf.read(member)
            if is_decorative_image(raw, min_px=min_img_px) and not alt.strip():
                stats["skipped_imgs"] += 1
                return ""
            img_seq += 1
            ext = image_suffix(member)
            img_name = f"fig_{img_seq:02d}{ext}"
            img_dir.mkdir(parents=True, exist_ok=True)
            (img_dir / img_name).write_bytes(raw)
            stats["kept_imgs"] += 1
            return f"![{alt or f'Figure {img_seq}'}](images/{stem}/{img_name})"

        new_line = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", repl_img, line)
        lines_out.append(new_line)

    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines_out)).strip() + "\n"
    return cleaned, stats


def process_mineru_zip(
    zip_path: Path,
    *,
    stem: str,
    out_dir: Path,
    keep_images: bool,
    min_img_px: int,
    keep_references: bool,
) -> tuple[Path, dict[str, int]]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        cl_members = [n for n in names if n.endswith("_content_list.json") or n.endswith("content_list.json")]
        md_members = [n for n in names if n.endswith(".md")]

        if cl_members:
            blocks = json.loads(zf.read(cl_members[0]).decode("utf-8", errors="replace"))
            md_content, stats = clean_content_list(
                blocks,
                zf=zf,
                stem=stem,
                out_dir=out_dir,
                keep_images=keep_images,
                min_img_px=min_img_px,
                keep_references=keep_references,
            )
        elif md_members:
            raw_md = zf.read(md_members[0]).decode("utf-8", errors="replace")
            md_content, stats = clean_fallback_md(
                raw_md,
                zf=zf,
                stem=stem,
                out_dir=out_dir,
                keep_images=keep_images,
                min_img_px=min_img_px,
                keep_references=keep_references,
            )
        else:
            raise RuntimeError(f"Zip 中未找到 content_list.json 或 .md 文件：{names[:10]}")

    if not md_content.strip():
        raise ValueError("解析结果为空，未写入 Markdown")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_md = out_dir / f"{stem}.md"
    out_md.write_text(md_content, encoding="utf-8")
    return out_md, stats


def run_api_batch(
    pdf_paths: list[Path],
    *,
    token: str,
    model_version: str,
    out_dir: Path,
    save_zip_dir: Path | None,
    keep_images: bool,
    min_img_px: int,
    keep_references: bool,
    poll_interval: int,
    max_wait: int,
) -> tuple[int, int]:
    ok_cnt = 0
    fail_cnt = 0
    files_payload = [{"name": p.name, "data_id": p.stem} for p in pdf_paths]
    req_body: dict[str, Any] = {
        "files": files_payload,
        "model_version": model_version,
        "enable_formula": True,
        "enable_table": True,
    }

    print(f"[mineru] 申请批量上传链接（{len(pdf_paths)} 篇，model={model_version}）...")
    resp = http_json("POST", f"{MINERU_API_BASE}/file-urls/batch", token=token, payload=req_body)
    if resp.get("code") != 0:
        raise RuntimeError(f"申请上传链接失败：code={resp.get('code')}")

    data = resp.get("data") or {}
    batch_id = data.get("batch_id")
    file_urls = data.get("file_urls") or []
    if not batch_id or len(file_urls) != len(pdf_paths):
        raise RuntimeError(f"返回字段异常：上传链接数 {len(file_urls)}")

    for pdf_p, up_url in zip(pdf_paths, file_urls):
        print(f"[upload] {pdf_p.name} ({pdf_p.stat().st_size / 1024:.1f} KB)...")
        put_file_presigned(up_url, pdf_p)

    print("[poll] 已上传完成，开始轮询解析状态...")
    stem_by_name = {p.name: p.stem for p in pdf_paths}
    processed: set[str] = set()
    start_ts = time.time()

    with tempfile.TemporaryDirectory(prefix="mineru_zip_") as tmp_dir:
        while len(processed) < len(pdf_paths):
            if time.time() - start_ts > max_wait:
                print(f"[warn] 轮询超过最大等待时间 {max_wait}s，剩余 {len(pdf_paths) - len(processed)} 篇未完成。", file=sys.stderr)
                fail_cnt += len(pdf_paths) - len(processed)
                break
            time.sleep(poll_interval)
            poll_resp = http_json("GET", f"{MINERU_API_BASE}/extract-results/batch/{batch_id}", token=token)
            if poll_resp.get("code") != 0:
                print(f"[warn] 轮询返回异常：code={poll_resp.get('code')}", file=sys.stderr)
                continue
            d_obj = poll_resp.get("data") or {}
            items = d_obj.get("extract_result") or d_obj.get("extract_results") or []
            for item in items:
                fname = str(item.get("file_name") or "")
                state = str(item.get("state") or "").lower()
                if fname not in stem_by_name or fname in processed:
                    continue
                if state == "done":
                    zip_url = str(item.get("full_zip_url") or "")
                    stem = stem_by_name[fname]
                    if not zip_url:
                        print(f"[fail] {fname}: state=done 但缺少 full_zip_url", file=sys.stderr)
                        fail_cnt += 1
                        processed.add(fname)
                        continue
                    zip_dest = (save_zip_dir / f"{stem}_mineru.zip") if save_zip_dir else (Path(tmp_dir) / f"{stem}.zip")
                    try:
                        download_binary(zip_url, zip_dest)
                        out_md, stats = process_mineru_zip(
                            zip_dest,
                            stem=stem,
                            out_dir=out_dir,
                            keep_images=keep_images,
                            min_img_px=min_img_px,
                            keep_references=keep_references,
                        )
                        print(
                            f"[ok] {out_md.name} | 保留图 {stats['kept_imgs']} 张（过滤小图 {stats['skipped_imgs']}）"
                            f" | 表格 {stats['tables']} | 去噪块 {stats['dropped_noise']}"
                            f" | 截断参考文献={'是' if stats['truncated_refs'] else '否'}"
                        )
                        ok_cnt += 1
                    except Exception as e:
                        print(f"[fail] {fname} 清洗失败：{type(e).__name__}", file=sys.stderr)
                        fail_cnt += 1
                    processed.add(fname)
                elif state in ("failed", "error"):
                    print(f"[fail] {fname}: 解析失败，请在 MinerU 检查任务状态", file=sys.stderr)
                    fail_cnt += 1
                    processed.add(fname)
                else:
                    prog = item.get("extract_progress") or {}
                    p_str = (
                        f" ({prog.get('extracted_pages')}/{prog.get('total_pages')}页)"
                        if isinstance(prog, dict) and prog.get("total_pages")
                        else ""
                    )
                    print(f"  [wait] {fname}: {state}{p_str}")

    return ok_cnt, fail_cnt


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except Exception:
            pass
    parser = argparse.ArgumentParser(
        description="调用 MinerU v4 云端 API（或清洗本地 MinerU zip），将 PDF 论文转为带正文图表且无页眉页脚/参考文献噪声的干净 Markdown"
    )
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--in-dir", default="", help="云端：上传目录中待转换的 PDF")
    inputs.add_argument("--pdf", default="", help="云端：上传单个 PDF 文件")
    inputs.add_argument("--from-zip", default="", help="直接清洗已下载的 MinerU 结果 zip（离线不调 API）")
    parser.add_argument("--out-dir", required=True, help="输出干净 Markdown 目录（如 <课题目录>/02_clean_md）")
    parser.add_argument("--stem", default="", help="配合 --from-zip 使用的输出文件名主干（如 P001）")
    parser.add_argument("--model", choices=("vlm", "pipeline"), default="vlm", help="MinerU 云端解析模型（默认 vlm）")
    parser.add_argument("--batch-size", type=int, default=20, help="每批上传 PDF 数（默认 20，上限 50）")
    parser.add_argument("--overwrite", action="store_true", help="覆盖 --out-dir 中已存在的同名 .md（默认增量跳过）")
    parser.add_argument("--no-images", action="store_true", help="只保留图注文字，不提取保存图片文件")
    parser.add_argument("--min-img-px", type=int, default=120, help="过滤装饰小图/Logo 的最小像素阈值（默认 120）")
    parser.add_argument("--keep-references", action="store_true", help="保留文末参考文献列表（默认自动截断省 token）")
    parser.add_argument("--save-zip-dir", default="", help="可选：保存原始 MinerU zip 归档的目录（如 01_raw/_archive/mineru_zips）")
    parser.add_argument("--poll-interval", type=int, default=5, help="轮询间隔秒数（默认 5）")
    parser.add_argument("--max-wait", type=int, default=600, help="单批最大等待秒数（默认 600）")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    keep_images = not args.no_images

    if args.from_zip:
        zp = Path(args.from_zip).resolve()
        if not zp.exists():
            print(f"ERROR: 找不到 zip 文件：{zp}", file=sys.stderr)
            return 1
        stem = args.stem or re.sub(r"_mineru$", "", zp.stem)
        if not stem.strip() or stem in {".", ".."} or any(c in stem for c in "/\\:"):
            parser.error("--stem 应为文件名主干（如 P001），不能包含路径")
        if not args.overwrite and (out_dir / f"{stem}.md").exists():
            print(f"[skip] {stem}.md 已存在，如需重新转换请加 --overwrite。")
            return 0
        out_md, stats = process_mineru_zip(
            zp,
            stem=stem,
            out_dir=out_dir,
            keep_images=keep_images,
            min_img_px=args.min_img_px,
            keep_references=args.keep_references,
        )
        print(f"[ok] 离线清洗完成 -> {out_md} | stats={stats}")
        return 0

    pdfs: list[Path] = []
    if args.pdf:
        p = Path(args.pdf).resolve()
        if not p.is_file() or p.suffix.lower() != ".pdf":
            print(f"ERROR: 需要有效的 PDF 文件：{p}", file=sys.stderr)
            return 1
        pdfs.append(p)
    elif args.in_dir:
        in_dir = Path(args.in_dir).resolve()
        if not in_dir.is_dir():
            print(f"ERROR: 找不到输入目录：{in_dir}", file=sys.stderr)
            return 1
        pdfs = sorted(p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")

    todo: list[Path] = []
    skipped = 0
    for p in pdfs:
        if not args.overwrite and (out_dir / f"{p.stem}.md").exists():
            skipped += 1
            continue
        todo.append(p)

    if not todo:
        print(f"[skip] 共发现 {len(pdfs)} 篇 PDF，均已有同名 Markdown（跳过 {skipped} 篇；如需重跑请加 --overwrite）。")
        return 0

    token = get_mineru_token()
    if not token:
        print(
            "ERROR: 未找到 MINERU_API_KEY（请设置用户环境变量 MINERU_API_KEY 或写入 ~/.config/research-keys.env）。",
            file=sys.stderr,
        )
        return 1

    save_zip_dir = Path(args.save_zip_dir).resolve() if args.save_zip_dir else None
    batch_size = max(1, min(args.batch_size, 50))
    total_ok = 0
    total_fail = 0

    for i in range(0, len(todo), batch_size):
        chunk = todo[i : i + batch_size]
        ok_c, fail_c = run_api_batch(
            chunk,
            token=token,
            model_version=args.model,
            out_dir=out_dir,
            save_zip_dir=save_zip_dir,
            keep_images=keep_images,
            min_img_px=args.min_img_px,
            keep_references=args.keep_references,
            poll_interval=args.poll_interval,
            max_wait=args.max_wait,
        )
        total_ok += ok_c
        total_fail += fail_c

    print(f"[done] 转换完成：成功 {total_ok} 篇，失败 {total_fail} 篇，增量跳过 {skipped} 篇 -> {out_dir}")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
