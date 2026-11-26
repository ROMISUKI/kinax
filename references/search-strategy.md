# Stage 1a 自动化文献收集、中英文双轨分诊与三路雪球剧本

本协议指导 AI 在不盲搜水文、不硬撞付费墙、不误杀中文核心的前提下，用 **规则前置落盘 → 权威锚定 → 中英文多路召回 → 哨兵召回校验 → 双轨评级摘要分诊与轻量抽检 → 三路引文雪球** 完成高信噪比文献收集。

---

## 一、六步标准检索与筛选剧本

### Step 0：结构化筛选规则先落盘（开工必填）
开检前先在课题 `AGENTS.md` 填清并锁死以下 4 项（单代理跨会话或多 Agent 并发批筛共用同一把尺子）：
1. **时间窗与语种策略**（默认中英文双轨；中文核心按对标体系分级，不得因缺英文摘要或国际被引低误杀）；
2. **纳入标准（Inclusion）**与**排除标准（Exclusion）**；
3. **摘要级最低研究质量门槛**（在拉全文前挡掉明显撑不起结论的文献，如纯观点文、会议摘要、极小样本个案、不符要求的体外/动物模型，以及是否排除预印本）。

### Step 1：权威坐标锚定（先找顶刊 / 学会 / 大牛 / 种子论文）
先运行 `search_papers.py venues`，摸清国际领域最有话语权的期刊、核心作者、机构与高被引种子文献：

```bash
python3 "<skill_dir>/scripts/search_papers.py" venues --query "<主题英文核心词>" --from-year 2018 --out "<课题目录>/01_raw/exports/00_authority_map.md"
```

结合侦察报告、课题 PICO 与中文权威对标体系，确定本课题的 **中英文核心期刊白名单（T1/T2）** 与 **3~8 篇已知必引/哨兵文献**。

### Step 2：中英文四路互补召回（自动规则预过滤 + 知网/万方批量导入）
所有通道统一汇总并去重至 `01_raw/exports/candidates.csv`（脚本默认自动剔除已撤稿文献与 `Erratum / Correction / Letter / Editorial / Comment / Paratext` 噪声，并做预印本→正式版近似合并；`biomed` 模式可加 `--exclude-preprints`）：

1. **通道 A（指南、专家共识与经典里程碑）**：`--sort citations`；
2. **通道 B（近 3~5 年前沿与核心队列）**：`--from-year <近5年> --sort relevance`；
3. **通道 C（细分方法学 / 争议 / 并发症专题）**：针对课题细分问题单独拉一条精准检索；
4. **通道 D（中文文献正式通道 — 必做，绝不敷衍）**：
   - **知网（CNKI）/ 万方批量导出接入（主力）**：先生成可直接复制的高级检索式存为 `01_raw/exports/中文库检索式.md`，用户在已授权的高校/机构网络下于知网/万方批量导出题录（支持 **RIS `.ris`**、**RefWorks / NoteExpress / EndNote `.txt`/`.enw`**、或含摘要的 **CSV `.csv`**）存入 `01_raw/exports/`，运行一键导入合并：
     ```bash
     python3 "<skill_dir>/scripts/search_papers.py" import-cn "<课题目录>" --from "01_raw/exports/cnki_export.ris" "01_raw/exports/wanfang.csv" --append --out "01_raw/exports/candidates.csv"
     ```
   - **国际库中文补充**：同时可用 `search_papers.py search --lang zh --sources epmc,openalex` 补充抓取已被 PubMed / Europe PMC / OpenAlex 收录的中文顶刊（如中华系列期刊等），与知网/万方导出自动去重融合。

### Step 2.5：哨兵文献召回校验（防检索式盲区）
多路召回合并成 `candidates.csv` 后、进入摘要分诊前，必须跑一次**哨兵检验**，核查 Step 1 锁定的已知必引/种子论文有没有被检索式捞回：

```bash
python3 "<skill_dir>/scripts/search_papers.py" check-recall "<课题目录>" --from-authority-map "01_raw/exports/00_authority_map.md" --top 8
```
（若有手头已知必引清单，可用 `--sentinels <清单文件>` 一并检验。）若核心哨兵漏检偏高，立即检查同义词、MeSH 词或中文检索词并补召回，避免带着盲区往下跑。

### Step 3：双轨评级摘要分诊、轻量抽检与总目录自动生成（Abstract Triage）
1. **双轨评级标准（同时评估“来源硬实力”与“对本课题的实际重要度”）**：
   - **轨道 1 — 来源权威度 `authority`（+ `authority_reason`）**：
     - **`T1`**：国际顶刊/顶会/权威指南白皮书；**中文对标**：中华医学会系列顶刊、国家级学会临床指南与专家共识、中国科技期刊卓越行动计划领军/重点期刊、领域公认顶级中文核心期刊；
     - **`T2`**：主流同行评审 SCI/SSCI/EI 期刊；**中文对标**：CSCD 核心库、北大中文核心、CSSCI 来源期刊、中国科技核心（统计源）同行评审原创研究；
     - **`T3`**：一般普刊、行业分析、二手综述、未同行评审预印本（标注 `preprint`）。
   - **轨道 2 — 课题重要度 `importance_tier`（+ `importance_score` 0–100 + `importance_reason`）**：
     - **`S`（90–100，核心必引）**：直击课题核心问题的高证据指南/共识、里程碑 RCT、系统评价或关键本土队列；
     - **`A`（75–89，重点支撑）**：高质量支撑研究、细分方法/人群关键证据或重要中文核心研究；
     - **`B`（55–74，备选参考）**：相关但证据重复、间接外推或边界较远（可留库备查或作未入选原文备份）；
     - **`C`（<55，排除）**：主题偏远、质量/样本量不达门槛或已被更新版本覆盖。
   - **中英文分轨审视**：评估中文文献时重点看本土人群/临床/政策增量价值与期刊核心等级，**严禁仅因“国际被引为 0”或“无英文摘要”将其归为低权威并误删**。
2. **AI 摘要分诊 + 粗粒度质量门槛**（百篇以上可并发派发轻量批处理子代理每批 40~50 条初筛）：
   - 严格对照 `AGENTS.md` 中的纳入/排除标准与**摘要级最低质量门槛**（提前拦掉明显撑不起结论的个案/极小样本/无对照/会议摘要/纯观点文），输出 `screen_status`（`included`/`excluded` 或 `MAYBE`）、双轨评级字段（`authority`、`authority_reason`、`importance_tier`、`importance_score`、`importance_reason`）与 `exclude_reason`。
   - **无摘要条目强制规则**：缺失摘要（中文 < 20 字 / 英文 < 40 字符）的条目，**严禁仅凭标题硬判 `INCLUDE`**；标题与主题明显相关者一律标 `MAYBE（缺摘要待核）`，仅当标题/类型明显无关时标 `EXCLUDE`。
3. **父代理轻量一致性复核（低成本防误杀）**：
   - 批筛完成后，主控父代理无需全量重筛，但必须完成两项复核：① **逐条拍板全部 `MAYBE` 边界条目**（含缺摘要条目）；② **抽查 `EXCLUDE` 中高被引前 10 篇（或随机 5%~10%，中文单独抽查）**，防止重要文献或中文核心被批量误杀。
4. **注册入库、自动生成总目录与计数落盘**：
   - 将带双轨评级的分诊结果运行 `register_papers.py` 写入 `meta.json`（自动拦截撤稿、未评级默认 `unrated` 绝不虚高为 `T1`、对高相似标题打印 `[warn] 疑似重复`），脚本会**自动在 `01_raw/参考文献总目录.html` 生成带双轨评级与开关式筛选的交互总览页**（后续每次 `organize_raw.py` 也会自动同步刷新）；
   - 将本轮各步数量与主要排除理由填入 `STATUS.md` 的 **「文献筛选漏斗」表**。

### Step 4：三路引文滚雪球（向后共引 + 双轨向前施引 + 文献耦合）
首批核心文献入 `meta.json` 后，立刻跑三路滚雪球（自动对无 DOI/PMID 的中文文献做 OpenAlex 标题精确回退映射；未收录引文的中文文献如实报告映射率并跳过）：

```bash
python3 "<skill_dir>/scripts/search_papers.py" snowball "<课题目录>" --min-cocite 2 --forward-from-year 2021
```

- **向后高频共引（Backward Co-citation）**：严格遵守 `--min-cocite` 阈值（不静默绕过），捞回被多篇核心文献共同引用的经典奠基与方法学文献；
- **向前双轨施引（Forward Dual-Track）**：每篇高被引种子同时拉取 **Top 高被引施引** + **最新发表施引（`publication_date:desc`）**，防止近 1~2 年低被引新研究与反例被淹没；
- **文献耦合（Bibliographic Coupling）**：基于种子集高频共引的上游核心文献反查同时引用多篇这些上游文献的库外论文（共享参考文献数 `coupling_count >= 2`），能精准捞出**自身尚零被引/低被引的最新高相关中英文论文**（凡已被 OpenAlex 收录引文的中文文献均可直接参与共引与耦合）；
- 对 `01_raw/exports/snowball_candidates.csv` 做一轮快速摘要分诊 → `curated_snowball.csv` → `register_papers.py` 无损续编入 `meta.json`，并更新 `STATUS.md` 漏斗表。

---

## 二、无缝衔接 Stage 1b（自动拉全文 → 人工下载清单）

所有 `INCLUDE` 文献统一入 `meta.json` 后：
1. 运行 `fetch_fulltext.py --update-meta` 走官方 API / OA 瀑布流自动拉取能合法获取的 XML / PDF；
2. 运行 `organize_raw.py` 整理 4 文件夹并自动刷新 **`01_raw/参考文献总目录.html`** 与 **`01_raw/待人工下载清单.html`**——付费墙外文与中文核心期刊集中补齐到 `01_raw/manual_drop/` 后再次运行 `organize_raw.py` 收编即可。
