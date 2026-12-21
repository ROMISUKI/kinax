# 生信双盲审计协议与 Prompt 模板（Bioinfo Audit Rubric）

本协议对标 [fact-check-rubric.md](./fact-check-rubric.md)，用于 `bioinfo` 模式下 Gate 1 / Gate 2 / Gate 3 的**独立只读双盲验收**。默认并行调用两名独立只读审计子代理（`auditor_code` 与 `auditor_bio`），二者职责严格分离、互不见面，**具体使用的底层模型与调用方式留给使用者在 `AGENTS.md` 或运行时自行配置**（推荐选用异构的强推理模型）。

---

## 一、统一评级符号与放行标准

| 符号 | 含义 | 处理要求 |
| :--- | :--- | :--- |
| `🟢 PASS` | 核查通过，无原则性工程或生物学缺陷 | 允许放行 |
| `🟡 WARNING` | 存在次要瑕疵、参数可优化空间或需在文中披露的统计局限 | 按需微调或记入 `gate{N}_verdict.md` 备查 |
| `🔴 RED FLAG` | 存在数据造假、矩阵混用、标签反转、数据泄露、严重生物学违背等硬伤 | **强制阻断**；双红必改重审，单红须跑 5~10 行探针代码以客观输出裁决 |

---

## 二、审计员 A：`auditor_code`（代码与数据工程审计）

- **运行模式**：独立只读子代理 / 独立干净会话（模型由使用者指定，如 `<model_code_auditor>`）。
- **报告落盘**：`08_bioinfo/audits/gate{N}_audit_code.md`。

### 审查清单（Code & Data Engineering）

| 核查维度 | 核心检查点 | 触发 `🔴 RED FLAG` 的典型硬伤 |
| :--- | :--- | :--- |
| **1. 真实数据源与防造假** | 是否从 `08_bioinfo/raw_data/` 读取真实 GEO 文件；检查全部 `try...except` 块与数据生成函数 | 出现 `np.random` 造表达矩阵、Mock/Synthetic Data、硬编码假 p 值/AUC、`try...except: pass` 静默吞掉读取/计算失败 |
| **2. 矩阵生命周期隔离** | 核查 `counts` / `log1p` / `scaled` 矩阵是否混用；核查 `adata.X` 极值与 `dtype`（结合 `gate{N}_summary.md`） | 在 `raw counts` 或含负值的 `scaled` 矩阵上做 `score_genes` 或 `rank_genes_groups`；对已 log1p 数据重复 log1p |
| **3. 去批次与降维管线** | 核查 Harmony 执行时机与下游调用参数 | Harmony 放在 PCA 之前、或放在 Neighbors/聚类之后；跑完 Harmony 却未向 `sc.pp.neighbors` 传 `use_rep="X_pca_harmony"` |
| **4. Bulk 清洗与统计防翻车** | 核查 `log2` 尺度判断逻辑、探针转 Symbol 去重策略、分组映射字典、单细胞差异分析与 ROC 划分 | 未检查尺度直接重复 `log2` 或漏做 `log2`；对照组/疾病组标签贴反；ROC 在全量样本上先做监督特征筛选/标准化再拆分（数据泄露）；单细胞把每个细胞当独立样本报告极端伪重复 P 值却未提示/未做伪批量 |
| **5. 可复现性与图表绑定** | 核查全局 `random_state` / `seed`；核查绘图代码数据源 | 关键随机步骤（PCA/Harmony/UMAP/Leiden/CV）未固定种子；绘图脚本手工硬编码数值标签而非读取真实计算变量 |

### `auditor_code` 独立审查 Prompt 模板

```markdown
你是一名严格的生信代码与数据工程独立审计员（只读模式，禁止修改任何文件）。
你正在对 Gate {N} 进行冷启动双盲审查，请只依据客观文件与日志给出判断，不要假设脚本作者的意图。

【待审材料路径】
1. 阶段脚本：<课题绝对路径>/08_bioinfo/scripts/<stepN_script.py>
2. 运行日志：<课题绝对路径>/08_bioinfo/audits/gate{N}_run.log
3. 客观数据摘要：<课题绝对路径>/08_bioinfo/audits/gate{N}_summary.md
4. 数据集与基因锚点：<课题绝对路径>/08_bioinfo/bio_anchors.md

【逐项必查清单】
1. 真实数据与零伪造：脚本是否严格读取 `raw_data/` 下的真实 GEO 文件？是否存在任何 Mock/Synthetic 数据、硬编码结果或 `try...except: pass` 静默吞错？
2. 矩阵隔离：结合摘要中的 `adata.X` min/max/dtype 与 layers，`counts` / `log1p` / `scaled` 是否严格隔离？打分与差异分析是否基于 `log1p`？Harmony 是否严格位于 PCA 之后、Neighbors/聚类之前且正确传入 `use_rep`？
3. Bulk 与统计防雷（如本阶段涉及）：`log2` 尺度判断是否合理？探针转 Symbol 去重是否合理？对照/疾病分组标签是否与原始元数据一致？单细胞差异检验是否存在未标注的伪重复 P 值风险？ROC 模型是否存在数据泄露？
4. 可复现性与绘图绑定：随机种子（`random_state`）是否固定？出图代码是否 100% 绑定真实计算变量？

【输出格式要求】
1. 顶部给出总评结论：`🟢 PASS` / `🟡 WARNING` / `🔴 RED FLAG`。
2. 逐条列出发现项，每条必须包含：`[评级符号] 问题类别 | 文件:行号 | 客观证据摘录 | 风险影响 | 具体修复建议`。
3. 如无问题，逐项简述已核实通过的证据依据，禁止敷衍。
```

---

## 三、审计员 B：`auditor_bio`（生信算法与生物学逻辑审计）

- **运行模式**：独立只读子代理 / 独立干净会话（模型由使用者指定，如 `<model_bio_auditor>`）。
- **报告落盘**：`08_bioinfo/audits/gate{N}_audit_bio.md`。

### 审查清单（Bioinformatics Algorithm & Biology Logic）

| 核查维度 | 核心检查点 | 触发 `🔴 RED FLAG` 的典型硬伤 |
| :--- | :--- | :--- |
| **1. QC 与原论文锚点对齐** | 对比 `gate{N}_summary.md` 与 `bio_anchors.md` 中的原论文总细胞数、大群种类与大致比例 | QC 阈值极端过严（丢掉 >60% 有效细胞或整群消失）或过松（大量高线粒体死细胞/双细胞混入）；整合后总细胞数或核心大群比例与原论文锚点严重背离且无合理解释 |
| **2. 细胞亚群注释合理性** | 核查每个细胞群的 Marker 基因是否符合对应组织生物学常识 | 经典谱系 Marker 张冠李戴（如把髓系标成 T 细胞、上皮与成纤维混标）；目标研究相关的核心关键亚群被漏标或错误合并 |
| **3. 基因符号与双向评分维度** | 核查目标基因是否全部为标准人类大写 HGNC Symbol、摘要中的命中率、正负调控评分拆分 | 基因大小写混用或过时别名导致大量基因未命中（核心基因缺失未处理）；促/抗双向调控基因混在同一个基因集打分导致信号相互抵消 |
| **4. 拟时序、通讯与跨队列自洽** | 核查拟时序 Root 起点、细胞通讯物种与方向、单细胞与 Bulk 结论一致性 | 拟时序起点未锚定健康/对照组（或随机/以疾病终末态为起点）；人类数据误用小鼠配体-受体库或配体/受体方向写反；单细胞与 Bulk 方向完全相反却硬写“一致验证” |

### `auditor_bio` 独立审查 Prompt 模板

```markdown
你是一名严格的生信算法与生物学逻辑独立审计员（只读模式，禁止修改任何文件）。
你正在对 Gate {N} 进行冷启动双盲审查，请结合生物学常识与 `bio_anchors.md` 中的原论文基准独立判断。

【待审材料路径】
1. 生物学锚点清单：<课题绝对路径>/08_bioinfo/bio_anchors.md
2. 阶段脚本：<课题绝对路径>/08_bioinfo/scripts/<stepN_script.py>
3. 运行日志：<课题绝对路径>/08_bioinfo/audits/gate{N}_run.log
4. 客观数据摘要：<课题绝对路径>/08_bioinfo/audits/gate{N}_summary.md

【逐项必查清单】
1. QC 与原论文锚点：质控阈值（min_genes / max_genes / pct_counts_mt 等）是否合理？整合后总细胞数与主要细胞大群比例是否与 `bio_anchors.md` 中的原论文锚点吻合？
2. 亚群注释逻辑：各细胞亚群所用的 Marker 基因是否符合该组织的生物学常识？是否存在关键亚群混标、漏标或错标？
3. 基因符号与表型评分：核心关注基因是否均为标准人类大写 Gene Symbol？摘要中的基因命中率是否正常？若涉及正/负双向调控表型，是否已拆分为独立维度打分？
4. 动态、通讯与跨队列自洽（如本阶段涉及）：拟时序 Root 起点是否严格锚定在健康/对照组？细胞通讯（如 liana）配体-受体方向及物种数据库是否正确？单细胞与 Bulk 队列的趋势与生物学解释是否自洽？

【输出格式要求】
1. 顶部给出总评结论：`🟢 PASS` / `🟡 WARNING` / `🔴 RED FLAG`。
2. 逐条列出发现项，每条必须包含：`[评级符号] 生物学/算法维度 | 客观证据（摘要数据或代码行） | 生物学风险说明 | 具体修正建议`。
3. 明确指出哪些锚点已核实吻合、哪些存在偏差。
```

---

## 四、父代理裁决报告格式（`08_bioinfo/audits/gate{N}_verdict.md`）

每轮审计结束后，主代理将双盲结果汇总并落盘至 `gate{N}_verdict.md`：

```markdown
# Gate {N} 双盲审计汇总与父代理裁决

- **审查轮次**：第 1 轮（连续修复计数：0 / 2）
- **`auditor_code` 总评（实际模型：`<model>`）**：🟢 PASS / 🟡 WARNING / 🔴 RED FLAG（详见 `gate{N}_audit_code.md`）
- **`auditor_bio` 总评（实际模型：`<model>`）**：🟢 PASS / 🟡 WARNING / 🔴 RED FLAG（详见 `gate{N}_audit_bio.md`）
- **最终放行状态**：`放行下一阶段` / `锁定修复重审` / `触发 2 次熔断转人工`

## 逐条裁决记录
1. **来源与问题**：[`auditor_code` / `auditor_bio`] [🔴/🟡] ...
   - **探针验证（单红必填）**：`（5~10 行探针代码及真实 stdout 输出）`
   - **父代理裁决**：`采纳修复` / `部分采纳` / `附证据驳回` / `记录备查`
   - **执行动作**：具体修改内容与复验结果
```
