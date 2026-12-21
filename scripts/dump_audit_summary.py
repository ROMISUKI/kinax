#!/usr/bin/env python3
"""Dump objective AnnData (.h5ad) audit summary in Markdown for dual-blind review.

Computes matrix statistics safely on sparse or dense matrices without converting
large sparse matrices to dense arrays, checks NaN/Inf/negativity/integer-ness,
summarizes cell cluster/annotation distributions, and reports target gene hit
rates (including case-insensitive mismatch warnings).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_OBS_CANDIDATES = (
    "cell_type",
    "celltype",
    "cell_type_major",
    "annotation",
    "leiden",
    "louvain",
    "cluster",
    "clusters",
    "group",
    "condition",
    "disease",
    "sample",
    "orig.ident",
    "batch",
)


def parse_genes(genes_arg: str | None, genes_file: str | None) -> list[str]:
    genes: list[str] = []
    if genes_arg:
        for tok in genes_arg.replace(";", ",").split(","):
            g = tok.strip()
            if g:
                genes.append(g)
    if genes_file:
        p = Path(genes_file)
        if not p.exists():
            print(f"[FAIL-FAST] Genes file not found: {p}", file=sys.stderr)
            sys.exit(1)
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for tok in line.replace(";", ",").split(","):
                g = tok.strip()
                if g:
                    genes.append(g)
    # preserve order, deduplicate
    seen: set[str] = set()
    uniq: list[str] = []
    for g in genes:
        if g not in seen:
            seen.add(g)
            uniq.append(g)
    return uniq


def inspect_matrix(mat, np, sp) -> dict:
    """Inspect dense or scipy sparse matrix without OOM dense conversion."""
    shape = tuple(int(x) for x in mat.shape)
    total = shape[0] * shape[1]
    is_sparse = sp.issparse(mat)
    dtype = str(mat.dtype)

    if is_sparse:
        data = mat.data
        nnz = int(mat.nnz)
        has_implicit_zero = nnz < total
        fmt = f"sparse ({type(mat).__name__})"
    else:
        arr = np.asarray(mat)
        data = arr.ravel()
        nnz = int(np.count_nonzero(data))
        has_implicit_zero = False
        fmt = "dense"

    if data.size == 0:
        return {
            "shape": shape,
            "format": fmt,
            "dtype": dtype,
            "nnz": 0,
            "sparsity_pct": 100.0,
            "min": 0.0,
            "max": 0.0,
            "has_negative": False,
            "has_nan": False,
            "has_inf": False,
            "integer_like": True,
        }

    has_nan = bool(np.isnan(data).any())
    has_inf = bool(np.isinf(data).any())
    finite = data[np.isfinite(data)]

    if finite.size == 0:
        vmin, vmax = float("nan"), float("nan")
        has_neg = False
        integer_like = False
    else:
        vmin = float(finite.min())
        vmax = float(finite.max())
        if has_implicit_zero:
            vmin = min(vmin, 0.0)
            vmax = max(vmax, 0.0)
        has_neg = vmin < 0.0
        # Check integer-like on up to 200,000 entries for speed
        sample = finite if finite.size <= 200_000 else finite[:200_000]
        integer_like = bool(np.allclose(sample, np.round(sample), atol=1e-6))

    sparsity = (1.0 - (nnz / total)) * 100.0 if total > 0 else 0.0
    return {
        "shape": shape,
        "format": fmt,
        "dtype": dtype,
        "nnz": nnz,
        "sparsity_pct": sparsity,
        "min": vmin,
        "max": vmax,
        "has_negative": has_neg,
        "has_nan": has_nan,
        "has_inf": has_inf,
        "integer_like": integer_like,
    }


def format_matrix_row(name: str, stats: dict) -> str:
    return (
        f"| `{name}` | {stats['shape'][0]:,} x {stats['shape'][1]:,} | {stats['format']} | "
        f"`{stats['dtype']}` | {stats['min']:.4g} | {stats['max']:.4g} | "
        f"{'YES' if stats['has_negative'] else 'no'} | "
        f"{'YES' if stats['integer_like'] else 'no'} | "
        f"{'YES' if (stats['has_nan'] or stats['has_inf']) else 'no'} |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract objective Markdown audit summary from a Scanpy/AnnData .h5ad checkpoint."
    )
    parser.add_argument("--h5ad", required=True, help="Path to input .h5ad file")
    parser.add_argument(
        "--genes",
        default=None,
        help="Comma-separated gene symbols from the study protocol",
    )
    parser.add_argument(
        "--genes-file",
        default=None,
        help="Optional text file with target genes (one per line or comma-separated)",
    )
    parser.add_argument(
        "--cluster-cols",
        default=None,
        help="Comma-separated adata.obs columns to summarize (auto-detected if omitted)",
    )
    parser.add_argument("--out", required=True, help="Output Markdown summary path")
    args = parser.parse_args()

    h5ad_path = Path(args.h5ad)
    if not h5ad_path.exists() or h5ad_path.stat().st_size == 0:
        print(f"[FAIL-FAST] .h5ad file missing or empty: {h5ad_path}", file=sys.stderr)
        sys.exit(1)

    try:
        import anndata as ad
        import numpy as np
        import scipy.sparse as sp
    except ImportError as exc:
        print(
            f"[FAIL-FAST] Missing required Python package ({exc}). "
            "Run this script using the Python/Conda environment with anndata/scanpy installed.",
            file=sys.stderr,
        )
        sys.exit(1)

    adata = ad.read_h5ad(h5ad_path)
    genes = parse_genes(args.genes, args.genes_file)

    lines: list[str] = []
    lines.append(f"# AnnData 客观审计摘要：`{h5ad_path.name}`")
    lines.append("")
    lines.append(f"- **生成时间 (UTC)**：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- **文件大小**：{h5ad_path.stat().st_size / (1024 * 1024):.2f} MB")
    lines.append(f"- **总细胞数 (`n_obs`)**：`{adata.n_obs:,}`")
    lines.append(f"- **总基因数 (`n_vars`)**：`{adata.n_vars:,}`")
    lines.append(f"- **是否含 `adata.raw`**：`{'是 (' + str(adata.raw.n_vars) + ' genes)' if adata.raw is not None else '否'}`")
    lines.append(f"- **`adata.layers` 键**：`{list(adata.layers.keys())}`")
    lines.append(f"- **`adata.obsm` 键**：`{ {k: tuple(v.shape) for k, v in adata.obsm.items()} }`")
    lines.append(f"- **`adata.uns` 键**：`{sorted(list(adata.uns.keys()))}`")
    lines.append("")

    # Matrix integrity table
    lines.append("## 一、表达矩阵完整性检查（counts / log1p / scaled 隔离核验）")
    lines.append("")
    lines.append("| 矩阵槽位 | 维度 (cells x genes) | 存储格式 | dtype | min | max | 含负值 | 近似整数 | 含 NaN/Inf |")
    lines.append("| :--- | :--- | :--- | :--- | ---: | ---: | :---: | :---: | :---: |")
    lines.append(format_matrix_row("adata.X", inspect_matrix(adata.X, np, sp)))
    if adata.raw is not None:
        lines.append(format_matrix_row("adata.raw.X", inspect_matrix(adata.raw.X, np, sp)))
    for layer_name in sorted(adata.layers.keys()):
        lines.append(format_matrix_row(f"layers[{layer_name}]", inspect_matrix(adata.layers[layer_name], np, sp)))
    lines.append("")

    # obs grouping summary
    if args.cluster_cols:
        obs_cols = [c.strip() for c in args.cluster_cols.split(",") if c.strip() in adata.obs.columns]
    else:
        obs_cols = [c for c in DEFAULT_OBS_CANDIDATES if c in adata.obs.columns]

    lines.append("## 二、细胞聚类 / 亚群 / 分组计数分布")
    lines.append("")
    if not obs_cols:
        lines.append(f"未检测到预设分组列。当前 `adata.obs` 列名：`{list(adata.obs.columns)}`")
        lines.append("")
    else:
        for col in obs_cols:
            vc = adata.obs[col].astype(str).value_counts(dropna=False)
            lines.append(f"### `obs['{col}']`（共 {len(vc)} 类）")
            lines.append("")
            lines.append("| 类别 | 细胞数 | 占比 (%) |")
            lines.append("| :--- | ---: | ---: |")
            for k, cnt in vc.head(40).items():
                pct = (cnt / adata.n_obs * 100.0) if adata.n_obs else 0.0
                lines.append(f"| `{k}` | {int(cnt):,} | {pct:.2f}% |")
            if len(vc) > 40:
                lines.append(f"| *（其余 {len(vc) - 40} 类已省略）* | - | - |")
            lines.append("")

    # Numeric score columns quick check
    score_cols = [c for c in adata.obs.columns if "score" in c.lower() or "pseudotime" in c.lower() or "dpt" in c.lower()]
    if score_cols:
        lines.append("## 三、评分与拟时序数值列概览")
        lines.append("")
        lines.append("| `adata.obs` 列名 | min | median | mean | max | NaN 数 |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: |")
        for col in score_cols:
            s = adata.obs[col]
            if np.issubdtype(s.dtype, np.number):
                arr = s.to_numpy(dtype=float)
                n_nan = int(np.isnan(arr).sum())
                fin = arr[np.isfinite(arr)]
                if fin.size > 0:
                    lines.append(
                        f"| `{col}` | {fin.min():.4g} | {np.median(fin):.4g} | {fin.mean():.4g} | {fin.max():.4g} | {n_nan} |"
                    )
                else:
                    lines.append(f"| `{col}` | NaN | NaN | NaN | NaN | {n_nan} |")
        lines.append("")

    # Target gene hit rate
    if genes:
        var_set = set(map(str, adata.var_names))
        upper_map: dict[str, list[str]] = {}
        for v in var_set:
            upper_map.setdefault(v.upper(), []).append(v)

        raw_set = set(map(str, adata.raw.var_names)) if adata.raw is not None else set()

        hit_exact = [g for g in genes if g in var_set]
        hit_raw_only = [g for g in genes if g not in var_set and g in raw_set]
        missing = [g for g in genes if g not in var_set and g not in raw_set]
        case_mismatch = {
            g: upper_map[g.upper()]
            for g in missing
            if g.upper() in upper_map
        }

        lines.append("## 四、核心关注基因命中率核验")
        lines.append("")
        lines.append(f"- **输入核心基因总数**：`{len(genes)}`")
        lines.append(f"- **`adata.var_names` 精确命中**：`{len(hit_exact)} / {len(genes)}`（{len(hit_exact)/len(genes)*100:.1f}%）")
        if adata.raw is not None:
            lines.append(f"- **仅在 `adata.raw.var_names` 命中**：`{len(hit_raw_only)}`")
        lines.append(f"- **完全缺失数**：`{len(missing)}`")
        lines.append("")
        lines.append(f"- **精确命中列表**：`{', '.join(hit_exact) if hit_exact else '无'}`")
        if hit_raw_only:
            lines.append(f"- **仅在 `adata.raw` 命中**：`{', '.join(hit_raw_only)}`")
        lines.append(f"- **缺失列表**：`{', '.join(missing) if missing else '无'}`")
        if case_mismatch:
            lines.append(f"- **⚠️ 大小写疑似失配（请检查物种/符号规范）**：`{case_mismatch}`")
        lines.append("")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Audit summary written to: {out_path}")


if __name__ == "__main__":
    main()
