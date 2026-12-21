# 模式 D：`bioinfo`（生信二次挖掘与双盲审计 — Python/Scanpy 严谨模式）

适用于对文献假说进行公开数据集（GEO scRNA-seq / Bulk RNA-seq）的代码级二次挖掘验证，或用户明确要求“做生信分析 / 跑单细胞 / 挖掘 GEO 数据”。本模式以 **Python（Scanpy 生态）默认优先**、**物理目录隔离**、**Fail-Fast 零伪造** 与 **3 阶段双盲硬门禁（Stage-Gate）** 为核心铁律。

---

## 一、标准工作区目录（物理隔离于 `08_bioinfo/`）

所有生信脚本、原始数据、检查点、审计报告与图表**必须**统一存放于 `<课题目录>/08_bioinfo/`，**严禁修改或污染 `01_raw/`~`07_final/` 文献综述目录**：

```text
<课题目录>/08_bioinfo/
├── bio_anchors.md          # 生物学锚点清单（数据集 GSE、标准 Gene Symbol、原论文对照基准、模块裁剪说明）
├── raw_data/               # 本地下载的真实 GEO 原始文件（严禁放模拟数据）
├── scripts/                # 按阶段命名的可执行脚本
│   ├── step1_qc_cluster_score.py
│   ├── step2_trajectory_comm.py
│   └── step3_bulk_plots.py
├── checkpoints/            # 阶段存盘检查点（供下一阶段与探针脚本直接读取）
│   ├── step1_annotated_scored.h5ad
│   ├── step2_trajectory_comm.h5ad
│   └── step3_bulk_results.csv
├── audits/                 # 每阶段客观数据摘要、双盲审计报告与父代理裁决
│   ├── gate1_summary.md    # dump_audit_summary.py 自动生成
│   ├── gate1_audit_code.md # 审计员 A（代码与数据工程）独立审计报告
│   ├── gate1_audit_bio.md  # 审计员 B（算法与生物学逻辑）独立审计报告
│   ├── gate1_verdict.md    # 父代理裁决与探针验证记录
│   └── ...                 # gate2_* / gate3_* 同理
└── figures/                # 高分辨率矢量图（.pdf / .svg，300 DPI）及预览 .png
```

---

## 二、环境约定与反幻觉铁律（Fail-Fast Policy）

### 1. 默认 Python 生态
- 优先采用 Python 生态：`scanpy`、`anndata`、`harmonypy`、`liana`、`gseapy`、`scikit-learn`、`scipy`、`statsmodels`、`seaborn`、`matplotlib`。
- 开工前先探测可用 Python / Conda 环境与关键依赖版本，将环境名、Python 版本与依赖版本记入 `08_bioinfo/bio_anchors.md` 或 `STATUS.md`。
- 数据下载优先使用内置脚本 [fetch_geo.py](../scripts/fetch_geo.py)，审计摘要使用内置脚本 [dump_audit_summary.py](../scripts/dump_audit_summary.py)。

### 2. 反幻觉与零伪造铁律（红线不可破）
1. **严禁造假与静默吞错（Fail-Fast）**：
   - 下载 GEO 数据失败、HTTP 非 200、文件体积为 0、压缩包损坏或格式不符时，**必须立即中止并向用户报告真实错误**；
   - **绝对禁止**生成模拟数据（Mock / Synthetic Data）、硬编码假数值、编造 p 值/AUC，或使用 `try...except: pass` 静默跳过关键步骤。
2. **矩阵生命周期严格隔离**：
   - 明确区分三类矩阵：`raw counts`（导入后立即备份至 `adata.layers["counts"]`）、`log1p` 标准化矩阵（`normalize_total` + `log1p` 后存入 `adata.layers["log1p"]` 并保留为默认 `adata.X` 或 `adata.raw`）、`scaled` 矩阵（`sc.pp.scale` 仅用于 PCA / 热图展示，绝不覆盖 `log1p`）；
   - **功能打分（`sc.tl.score_genes`）与差异分析（`sc.tl.rank_genes_groups`）严格基于 `log1p` 矩阵**（或使用 `counts` 走伪批量 DESeq2/PyDESeq2）；
   - **Harmony 去批次**必须严格在 `sc.tl.pca` **之后**、`sc.pp.neighbors` / UMAP / Leiden 聚类**之前**执行，且下游 `neighbors` 必须显式指定 `use_rep="X_pca_harmony"`。
3. **作图红线**：
   - 允许用 AI 优化 Python 绘图脚本的配色、字体、图例与排版；
   - **严禁**对真实科研数据图使用 AI 图像生成模型（如生图插件/扩散模型）重绘或“美化”，所有图表必须 100% 由真实计算结果经代码确定性生成。

---

## 三、3 阶段里程碑硬门禁（Stage-Gate）

以下为标准 **scRNA-seq + Bulk RNA-seq 联合验证** 3 阶段模板；若 `bio_anchors.md` 事先声明为纯 Bulk 或纯 scRNA-seq 课题，可按研究设计裁剪对应子模块（跳过项须在 `bio_anchors.md` 写明理由），但**3 阶段存盘与双盲门禁纪律不变**：

### Gate 1（地基关：真实数据、质控、去批次、注释与评分）
- **核心任务**：
  1. 用 `fetch_geo.py` 下载真实 GEO 原始文件至 `08_bioinfo/raw_data/`；
  2. 编写 `scripts/step1_qc_cluster_score.py`：读取真实矩阵 → 质控过滤（基因数、UMI、线粒体比例等）→ 备份 `counts` → `normalize_total` + `log1p` → 高变基因 → PCA → Harmony 去批次（`X_pca_harmony`）→ Neighbors / UMAP / Leiden 聚类 → 依据经典 Marker 完成细胞亚群注释 → 基于 `log1p` 矩阵计算核心功能/表型评分（双向调控表型按正负两个维度分别打分）；
  3. 固定全局 `random_state`；存盘 `checkpoints/step1_annotated_scored.h5ad`。
- **出关动作**：运行 `dump_audit_summary.py` 生成 `audits/gate1_summary.md` → 发起 Gate 1 双盲审计。

### Gate 2（动态与通讯关：拟时序轨迹与细胞通讯）
- **前置条件**：Gate 1 双盲审计通过且无未解决的 `🔴 RED FLAG`。
- **核心任务**：
  1. 编写 `scripts/step2_trajectory_comm.py`：加载 `checkpoints/step1_annotated_scored.h5ad`；
  2. **拟时序轨迹**（如 DPT / PAGA / Palantir）：**起点（Root）必须严格锚定在健康/正常对照组细胞**（明确记录 Root 细胞筛选逻辑），严禁随机选起点或以疾病组为起点；
  3. **细胞通讯分析**（`liana`）：显式指定物种对应的配体-受体数据库（如人类 `consensus`），明确发送者（Source）与接收者（Target）方向及显著性过滤阈值；
  4. 按需补充关键亚群差异表达（注意标注或采用样本级伪批量以防细胞级伪重复）与通路富集（`gseapy`）；
  5. 存盘 `checkpoints/step2_trajectory_comm.h5ad` 及通讯/富集 CSV 表。
- **出关动作**：运行 `dump_audit_summary.py` 生成 `audits/gate2_summary.md`（附通讯与轨迹核心输出摘要）→ 发起 Gate 2 双盲审计。

### Gate 3（验证与终审关：独立 Bulk 队列验证与矢量主图）
- **前置条件**：Gate 2 双盲审计通过且无未解决的 `🔴 RED FLAG`。
- **核心任务**：
  1. 编写 `scripts/step3_bulk_plots.py`：读取 `raw_data/` 真实 Bulk GEO 队列 → 显式检测是否已做 `log2` 转换（如按分位数/最大值判断）→ 探针转标准 Gene Symbol 并说明重复探针聚合策略（如取均值或最大表达）→ 核验样本分组标签（对照 vs 疾病，严禁贴反）；
  2. 执行核心基因/评分的组间差异、相关性检验及 ROC 诊断模型（须注明训练/验证划分或交叉验证方式，严禁在全量数据上先做监督筛选再评估导致数据泄露）；
  3. 生成 300 DPI 矢量主图（`.pdf` / `.svg`，附 `.png` 预览）至 `08_bioinfo/figures/`，所有数值标注直接引用计算变量；
  4. 存盘 `checkpoints/step3_bulk_results.csv`。
- **出关动作**：汇总 Bulk 统计指标与图件清单至 `audits/gate3_summary.md` → 发起 Gate 3 双盲审计。

### 文件级硬门禁规则
> 在 `08_bioinfo/audits/` 中同时落盘当前阶段的 `gate{N}_audit_code.md`、`gate{N}_audit_bio.md` 与 `gate{N}_verdict.md`，且所有 `🔴 RED FLAG` 均已闭环（修复复验通过，或单红经客观探针证据证实为误判并记录驳回）之前，**严禁编写或运行下一阶段代码**。

---

## 四、双盲子代理调度规范（Context Isolation，模型由用户自定）

每阶段运行结束后，主代理默认执行**严格上下文隔离的双盲并行审计**：

1. **打包 3 样客观材料**（使用课题相对路径）：
   - ① 当前阶段完整 `.py` 脚本；
   - ② 本次运行的终端日志（原件本地保留；交接副本脱敏，保留报错、警告及统计输出）；
   - ③ `dump_audit_summary.py` 生成的 `audits/gate{N}_summary.md`（外加 `bio_anchors.md`）。
2. **默认并行调用两个独立只读审计子代理**（遵循 `bioinfo-audit-rubric.md` 对应模板）：
   - **审计员 A（`auditor_code` — 代码与数据工程审计）**：只读模式，输出落盘至 `audits/gate{N}_audit_code.md`；
   - **审计员 B（`auditor_bio` — 算法与生物学逻辑审计）**：只读模式，输出落盘至 `audits/gate{N}_audit_bio.md`；
   - **模型配置留给使用者**：可使用当前模型的两个独立只读会话，或按课题 `AGENTS.md` 与运行时授权安排审计。跨模型调用或外发材料须取得对应授权。将实际使用的模型记入 `STATUS.md`，无法隔离时标为待审。
3. **严格隔离红线**：
   - **禁止**把主代理的自我辩解、思路推导或“我认为这里没问题”传入审计 Prompt；
   - **禁止**把 `auditor_code` 的审计结果透传给 `auditor_bio`，反之亦然。

---

## 五、标红裁决与 2 次修复熔断机制

收到 `gate{N}_audit_code.md` 与 `gate{N}_audit_bio.md` 后，主代理按以下矩阵裁决并写入 `audits/gate{N}_verdict.md`：

| 双盲审计组合 | 风险定级 | 强制处理动作 |
| :--- | :--- | :--- |
| **双红**（`auditor_code` 🔴 + `auditor_bio` 🔴） | 致命错误 | **立即锁死流程**，主代理定向修复脚本与数据，重跑当前阶段与摘要脚本，并重新提交双盲复审。 |
| **单红**（仅一方 🔴） | 高危争议 | 严禁凭空争辩或盲目修改。主代理必须编写 **5~10 行独立探针代码** 打印底层数据事实（如检查真实矩阵值、分组标签、基因命中与 Marker 分布），以客观输出裁决：确属缺陷则修复复审；确属审计误判则附探针输出写入 `gate{N}_verdict.md` 驳回。 |
| **仅黄**（含 🟡 无 🔴） | 一般提醒 | 按需微调，或在 `gate{N}_verdict.md` 记录原因与局限后放行下一阶段。 |
| **双绿**（`auditor_code` 🟢 + `auditor_bio` 🟢） | 验收通过 | 记录结论至 `gate{N}_verdict.md` 并更新 `STATUS.md`，放行下一阶段。 |

### 熔断机制（防死循环）
> 同一关卡的同一问题连续修复 **2 次** 后，在复审中仍被标为 `🔴 RED FLAG` 的，**必须立即停止自动修复循环**！主代理将两份审计报告、探针验证输出与原始运行报错整理汇总，直接呈报用户请求人工介入决策。
