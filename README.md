# Research Synthesis · 科研写作 Skill 与研笺

这里是段小段~

*（前排提醒：本项目不包含任何绕过付费墙、破解登录态或自动过验证码的代码）*

写综述时，碳基生物的并发数实在太低了。好不容易读完上百篇文献，写到一半，又得翻回去找：这个数字到底出自哪一篇？原文说的是「相关」，怎么改着改着就变成「导致」了？

我把自己整理文献、写稿和审稿的办法做成了这个 Skill。有个原则贯穿全程：**给作者更大的创作自由，给审查者更严格的评价标准，给客观错误设置确定性的程序检查。** 比如，一项关键研究值得单独写一段，就让它单独成段。审稿人要说清楚漏掉哪项比较会改变结论；至于润色时把 `0.05` 写成了 `0.5`，交给脚本先拦下来。

适用于**专题报告**（`report`）、**学术综述**（`review`）和**生物医疗循证调研**（`biomed` / `biomed+review`）。扩展流程支持**公开 GEO 数据二次分析**（`bioinfo` / `biomed+bioinfo`）及**系统评价与定量 Meta 分析**（`meta`）。已有稿件可直接进入[独立审稿](./references/writing-review.md)或[语言精修](./references/academic-deai-polish.md)。

写完稿子，我用配套的 **[研笺](./yanjian/README.md)** 对照原文、划选批注，逐处决定哪些建议写回稿件。两者共用同一个课题文件夹。Skill 可独立使用，研笺也可以单独读稿，不用配置模型。

| 想做什么 | 从这里开始 |
| --- | --- |
| 从检索、写作到审稿，使用自己的 Agent | [安装 Skill](#安装与快速开始) · [段小段的用法](#段小段的用法) |
| 在 Windows 上读稿、查引文、写批注 | [下载研笺 EXE](https://github.com/ROMISUKI/research-synthesis/releases/download/v1.0.0/YanJian.exe) · [使用说明](./yanjian/README.md) |
| 一次下载 Skill 和研笺 | [Windows x64 整套 ZIP](https://github.com/ROMISUKI/research-synthesis/releases/download/v1.0.0/Research-Synthesis-1.0.0-Windows-x64.zip) · [版本说明与校验值](https://github.com/ROMISUKI/research-synthesis/releases/tag/v1.0.0) |

---

## 核心特性

- **六阶段工作流**：检索筛选 → 清洗打锚点 → 结构化卡片与证据矩阵 → 大纲人工确认 → 分节回读精写及整稿独立审稿 → 事实核查、程序校验与正式引用渲染。
- **概念块（Facet）拆检索 + 中英文双轨无缝接入**：
  - 开检前将研究问题拆为 3~5 个子维度概念块（如干预/方法、诊断/评估、机制/组织学、安全性/不良事件），防检索维度偏斜；主题检索强制覆盖**标题 + 摘要**（禁止仅搜标题）。
  - 国际库支持 Europe PMC + OpenAlex 自动多路召回，脚本 L0 层**只做形式预过滤**（自动拦截已撤稿论文、Erratum/Letter/Editorial 噪声及可选预印本过滤，绝不按主题词或离体标本等歧义词一刀切判死）与近似标题去重（预印本自动优选正式版）；摘要分诊按证据语义精准排除（区分“主题无关直接排除”与“主题相关但关键边界未报标 `MAYBE`”，防误杀且防 `MAYBE` 爆炸；生医模式明确人体临床标本组织学 ≠ 动物/体外模型）。
  - 中文库支持 `import-cn` 一键解析知网（CNKI）/ 万方批量导出的 **RIS (`.ris`)、RefWorks / NoteExpress / EndNote (`.txt`/`.enw`)、GB18030/UTF-8 CSV (`.csv`)**，建立中英文期刊权威度对标体系避免中文核心被国际指标误杀，并辅以**中文指南/共识文末参考文献反查**补捞非核心目录中的高价值文献。
- **双轨评级 + 两份自动生成的交互式 HTML 面板**：
  - **轨道 1（来源权威度）**：`T1 / T2 / T3` + 依据；
  - **轨道 2（课题重要度）**：`S / A / B / C` + 0–100 评分 + 理由；
  - 每次注册、整理或渲染终稿引用后，自动在 `01_raw/` 刷新可离线双击打开的 **`参考文献总目录.html`**（全库双轨筛选总览 + **成稿去向追踪**：不强制全引所有卡片以免稀释论证，但每张已抽卡文献均交代「正文已引 / 入表附录 / 被更强覆盖 / 复核弃用」及未引用理由，防静默选择性引用）与 **`待人工下载清单.html`**（大号勾选框、开关式显眼筛选、按重要度排序、一键批量打开 DOI/PubMed/知网/万方链接）。
- **三路引文滚雪球（`snowball`）**：向后高频共引 + 双轨向前施引（高被引 + 最新发表防漏反例）+ 文献耦合（捞出零被引/低被引的最新同行论文），并对无 DOI 文献提供 OpenAlex 标题精确回退映射。
- **作者与审稿人分工**：作者逐句溯源，自主决定写法和引用密度。Stage 5.5 先让审稿人只读整稿、复述文章贡献，再对照大纲、证据矩阵和目标刊要求，指出论证断点。主代理逐项裁决，按需精修；程序辅助核对改稿前后的数字、单位、引用与措辞。
- **文献图表**：XML 可选下载原图，MinerU 解析 ZIP 可离线提取图文。大纲阶段可按需规划配图，定量图由数据生成，结构图优先 Mermaid/SVG。
- **冷启动对抗审查 + 父代理主权裁决 + DOI 真伪核验**：支持独立只读外审挑刺，但明确**父代理掌握全局终审主权**——所有外审建议须当作“待检验的问题”回源核验并逐条给出 `采纳 / 部分采纳 / 驳回` 裁决，持续分歧以父代理为准；`render_citations.py --verify-doi` 支持纯标准库联网核验 DOI Handle 注册与 Crossref 元数据一致性。
- **生信二次挖掘与双盲审计模块（`bioinfo` / `biomed+bioinfo`，可选进阶）**：所有产物物理隔离在 `08_bioinfo/`，默认 Python/Scanpy 生态下载真实 GEO 数据（Fail-Fast 零伪造），采用 3 阶段 Stage-Gate 存盘机制，并在每阶段结束后默认并行调用两个独立只读审计子代理（代码/数据工程审计 + 算法/生物逻辑审计，具体模型由使用者自由指定）完成双盲验收与 2 次修复熔断。
- **系统评价与 Meta 分析（可选扩展）**：在 `09_meta/` 分别核对检索与筛选、原始提数与偏倚、统计合并与图件。提供[操作规范](./references/mode-meta.md)和[双角色审计清单](./references/meta-audit-rubric.md)，具体统计脚本按研究方案编写。

---

## 工作流总览

```mermaid
flowchart TD
    S1["Stage 1a: 规则落盘 + 权威侦察 + 中英文召回<br/>哨兵校验 + 双轨评级分诊 + 三路雪球"] --> S1b["Stage 1b: 官方 API 瀑布流拉全文<br/>+ 交互式待补清单收编"]
    S1b --> S2["Stage 2: XML/HTML/PDF 清洗转 MD<br/>+ 注入 [P001-pY-sZ] 段落锚点"]
    S2 --> S3["Stage 3: 主控定 Schema + 分批抽结构化卡片<br/>+ 汇总横向证据矩阵 04_matrix.md"]
    S3 --> S4["Stage 4: 分类树 + 缺口补采 + 写作大纲<br/>05_outline.md（★ 唯一强制人工确认关口）"]
    S4 -->|"发现关键基线缺失"| S1
    S4 -->|"大纲确认通过"| S5["Stage 5: 按节回读原始 MD 精写草稿<br/>句级溯源 + 诚实标记 MATERIAL GAP"]
    S5 --> R["Stage 5.5: 整稿盲读 → 对照复读 → 作者裁决<br/>按需分语种润色"]
    R --> S6["Stage 6: 逐节事实核查 + 程序校验<br/>渲染正式引用终稿 07_final/"]
```

---

## 环境要求与依赖

### 1. 必需环境

- **Python 3.10+**：文献整理、离线清洗、成稿核对与引用渲染使用标准库。下文 `python3` 在 Windows 可换成 `py -3`。
- **支持 `SKILL.md` 的 Agent**：也可由研究者按文档手动执行各步。独立审稿可用同一模型的新会话，具体调用方式由使用者选择。

### 2. 可选增强依赖（按需安装）

| 工具 / 库                             | 用途                                                                                                        | 是否必需                                | 安装参考                                                                                                            |
| :------------------------------------ | :---------------------------------------------------------------------------------------------------------- | :-------------------------------------- | :------------------------------------------------------------------------------------------------------------------ |
| `PyMuPDF` (`pymupdf`)             | 在 `fetch_fulltext.py` 中深度校验 PDF 页面非空，以及在 `organize_raw.py` 中从 PDF 首页自动提取 DOI 归位 | 可选（未装时自动降级为 PDF 文件头校验） | `pip install pymupdf`                                                                                             |
| **MinerU** 或 **Docling** | Stage 2 中将纯 PDF（无 XML/HTML 的文献）高保真转为保留双栏顺序、公式与三线表的 Markdown                     | 可选（仅当库中存在纯 PDF 时推荐）       | 参考 [MinerU](https://github.com/opendatalab/MinerU) / [Docling](https://github.com/docling-project/docling) 官方文档 |
| **Chrome / Edge**               | 可选：将 `01_raw` 中仅有 XML/HTML 的文献按需导出为可供导师/合作者阅读的 PDF 文献包                        | 可选                                    | 系统自带浏览器即可                                                                                                  |
| `anndata`、`numpy`、`scipy` / `scanpy` | 读取 `.h5ad` 与生信分析 | 仅生信流程按需使用 | [生信指南](./references/mode-bioinfo.md) |
| R 或 Python 统计环境 | 定量合并、稳健性分析与绘图 | 仅 Meta 流程按需使用 | [Meta 指南](./references/mode-meta.md) |

---

## API 与凭证配置说明

脚本支持从**系统环境变量**或仓库外的 **`~/.config/research-keys.env`** 读取凭证。仓库中只保留空白配置模板。

| 环境变量名           | 对应服务与用途                                                                | 获取门槛                                                                                                           | 是否必需           |
| :------------------- | :---------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------- | :----------------- |
| `ACADEMIC_EMAIL`   | OpenAlex Polite Pool（提速）+ Unpaywall 合法 OA PDF 检索                      | 免费，填任意本人邮箱即可                                                                                           | **强烈推荐** |
| `OPENALEX_API_KEY` | OpenAlex API 密钥（更高并发与速率配额）                                       | 免费注册 [OpenAlex](https://openalex.org/)                                                                          | 可选               |
| `ELSEVIER_API_KEY` | Elsevier ScienceDirect Full-Text API（优先拉取无损 XML 全文）                 | 免费在 [Elsevier Developer Portal](https://dev.elsevier.com/) 申请；拉全文需机构/高校订阅 IP                        | 可选               |
| `WILEY_TDM_TOKEN`  | Wiley Text and Data Mining API（合法拉取 Wiley PDF，脚本内置 ≤3 req/s 限速） | 在 [Wiley TDM](https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining) 申请；需机构/高校订阅 IP | 可选               |
| `SPRINGER_API_KEY` | Springer Nature Open Access API（拉取 JATS XML 全文）                         | 免费在 [Springer Nature API Portal](https://dev.springernature.com/) 申请                                           | 可选               |
| `MINERU_API_KEY` | MinerU 云端 PDF 解析（会上传 PDF） | [MinerU](https://mineru.net/) | 仅在线解析需要，`--from-zip` 离线可用 |

> **无密钥起步**：可先用 Europe PMC 检索并获取开放全文，或导入知网、万方题录。OpenAlex 检索和引文滚雪球受服务端配额与认证要求限制。缺失全文可通过交互式 `待人工下载清单.html` 集中补齐。

*（段小段的小建议：英文文献先走官方 API 批量找全文，剩下的和需要手动补齐的中文文献一起看 `待人工下载清单.html`，省得来回翻表格~）*

### 配置方法（二选一）

**方式 A：使用本地密钥文件（推荐，跨平台通用）**
将仓库根目录的 [`research-keys.env.example`](./research-keys.env.example) 复制到 `~/.config/research-keys.env`（Windows 为 `%USERPROFILE%\.config\research-keys.env`）并填入自己的值：

```ini
ACADEMIC_EMAIL=your.name@example.org
OPENALEX_API_KEY=
ELSEVIER_API_KEY=
WILEY_TDM_TOKEN=
SPRINGER_API_KEY=
MINERU_API_KEY=
```

**方式 B：配置为系统环境变量**

- **Linux / macOS**：在 `~/.zshrc` 或 `~/.bashrc` 中 `export ACADEMIC_EMAIL="..."`
- **Windows (PowerShell)**：
  ```powershell
  [Environment]::SetEnvironmentVariable("ACADEMIC_EMAIL", "your.name@example.org", "User")
  ```

---

## 多 Agent / 跨工具协作模式（可选进阶）

### 段小段的用法

我做百篇级中英文综述时，用 **Google Antigravity（AGY）做主控**，搭配 **Codex CLI** 分批抽卡、独立核查。拿抽卡来说，我让 AGY 先读几篇代表作，定好每张卡要回答的问题；再按每批 15～20 篇分给 CLI，各批只写自己的 `03_cards/Pxxx.md`。最后由 AGY 汇总证据矩阵，和我确认大纲，逐节回读原文写稿。这样几个任务同时跑，也不会抢着改同一张表。

**工具随你换，交接材料按角色给。** 只有一个 Agent 也可以：把进度记在 `STATUS.md`，分批做完抽卡，再为审稿和核查分别开干净会话。`AGENTS.md` 记录课题规则，`meta.json` 管论文编号，换工具也能接着做。仓库里的 Python 脚本可以独立运行，无需安装 AGY 或 Codex CLI。

| 角色 | 先看什么 | 交回什么 |
| :--- | :--- | :--- |
| 主控与作者 | 课题规则、证据矩阵、确认过的大纲和本节原文 | 分节稿和合稿；回源核实审查意见，记录取舍理由 |
| 写作审稿人（Stage 5.5） | 首读只看整稿，先说自己读出了什么；复读才看大纲、矩阵、目标刊要求和作者样稿 | 哪个结论没讲清、推理在哪里断了、读者可能怎样误解。主控记入 `06_draft/writing_review.md` |
| 事实核查员（Stage 6） | 另起独立会话，对照稿件、完整矩阵和原文，包括没被引用的反例 | 有原文位置的事实疑点。主控逐条裁决，记入 `06_draft/audit_report.md` |

### 按成稿语言加载

| 任务 | 中文稿 | 英文稿 |
| :--- | :--- | :--- |
| [独立整稿审稿](./references/writing-review.md) | [主线、读者判断与中文学术表达](./references/review/zh.md) | [贡献、论证、比较关系与证据动词](./references/review/en.md) |
| [语言润色与体检](./references/academic-deai-polish.md) | [中文语序、指代、翻译腔](./references/polish/zh.md) | [限定范围、时态、作者与期刊风格](./references/polish/en.md) |

双语摘要或双语稿分区评阅，再对照两版的研究目的、条件、数字、方向和结论强度。语言指南随仓库提供。

---

## 安装与快速开始

### 1. 安装 Skill

将本仓库克隆或复制到你的 Agent 技能目录，也可以直接从仓库根目录运行脚本：

```bash
git clone https://github.com/ROMISUKI/research-synthesis.git research-synthesis
cd research-synthesis
```

### 2. 初始化一个新课题

```bash
# 模式可选：report | review | biomed | biomed+review
python3 scripts/init_topic.py "../my_research_topic" --title "你的课题名称" --mode review
```

初始化后会在目标目录自动生成标准文件夹、`AGENTS.md`、`STATUS.md`、`meta.json` 以及按模式定制的 `操作指南.md`。在你的 Agent 中打开课题目录，让它读取本仓库的 `SKILL.md` 并从 Stage 1a 开始。生信和 Meta 是可选扩展，分别按[生信指南](./references/mode-bioinfo.md)和 [Meta 指南](./references/mode-meta.md)建立专属目录。

### 3. 离线核对稿件

已有稿件时，可在仓库根目录运行：

```bash
python3 scripts/paper_check.py compare "润色前.md" "润色后.md"
python3 scripts/paper_check.py anchors "../my_research_topic"
```

`compare` 比较两个独立的 UTF-8 文本快照。`anchors` 检查 `06_draft/merged.md` 的段落锚点能否通过 `meta.json` 唯一定位到 `02_clean_md/` 中的原文段末，可用 `--input` 指定其他草稿。退出码：`0` 未检出受检问题，`1` 保护项变化或锚点等阻断项，`2` 输入错误，`3` 次序或措辞变化需复核。正确的调序也可能触发提醒；论断是否得到原文支持仍须回读。

### 4. 验证安装

在仓库根目录执行 `python3 -m unittest discover -s tests -v`。测试只使用临时目录中的合成样例，离线检查四种课题模板、改稿差异、XML 和 MinerU ZIP 清洗、原文锚点以及两种引用格式。

### 5. 用研笺审阅稿件（可选）

研笺运行需要 Windows 10/11 x64、.NET Framework 4.8 和 WebView2 Runtime。用整套 ZIP 时，将解压出的 `research-synthesis/` 放进技能目录，`YanJian.exe` 可单独放在工作区。源码仓库里的 [`yanjian/`](./yanjian/README.md) 提供构建与测试说明。

1. 双击 EXE，打开课题目录。点稿件中的引文，对照原文和中文译文。保留 `06_draft/merged.md` 中的段落锚点，方便从正式引文定位到原文。出现多个候选时需逐个核对。
2. 划选文字、写批注，勾选供参考的材料。例如，只选摘要里的两句话，允许参考整个结果章节。复制任务指令给你使用的 Agent，或在研笺里手动填写建议。
3. 回到研笺刷新，逐处勾选差异、确认写入。**参考范围可以很大，写入范围只有原选区。** 受检数值、引文等变化会阻断写入。原稿若已被其他编辑器修改，需重新定位。

研笺不内置模型。批注任务与译文保存在课题的 `.yanjian/` 下，本机还会保存索引与备份。外部 Agent 的文件访问权限和数据发送范围由其宿主控制，详见[交接与数据位置](./yanjian/README.md#数据位置)。

---

## 仓库目录与脚本速查

```text
research-synthesis/
├── SKILL.md                             # Skill 核心指令规范
├── README.md                            # 项目说明、环境与 API 指南
├── research-keys.env.example            # API 凭证配置模板
├── LICENSE                              # MIT License
├── tests/test_workflow.py               # 标准库离线集成测试
├── yanjian/                             # 可选 Windows 审阅台的源码、构建脚本与测试
├── assets/
│   ├── catalog_template.html            # 01_raw/参考文献总目录.html 复用模板
│   └── pending_checklist_template.html  # 01_raw/待人工下载清单.html 复用模板
├── references/
│   ├── search-strategy.md               # Stage 1a 检索、中文导入、哨兵校验、双轨评级与三路雪球剧本
│   ├── mode-report.md                   # 模式 A：专题研究报告规范
│   ├── mode-review.md                   # 模式 B：完整学术综述规范
│   ├── mode-biomed.md                   # 模式 C：生物医疗循证科研规范（含向生信验证交接清单）
│   ├── mode-bioinfo.md                  # 模式 D：生信二次挖掘与双盲审计 SOP（08_bioinfo/ 隔离）
│   ├── bioinfo-audit-rubric.md          # 生信双盲审计清单与可配置模型 Prompt 模板
│   ├── mode-meta.md                     # 系统评价与定量 Meta 分析（09_meta/ 隔离）
│   ├── meta-audit-rubric.md             # 统计及方法学独立审计
│   ├── synthesis-writing-guide.md       # Stage 5 作者指南与证据底线
│   ├── writing-review.md + review/      # Stage 5.5 整稿审稿协议与中英文指南
│   ├── academic-deai-polish.md + polish/ # 按语种精修与事实冻结
│   └── fact-check-rubric.md             # Stage 6 冷启动核查与父代理主权裁决协议
└── scripts/
    ├── init_topic.py                    # 一键初始化课题目录与模板文件
    ├── search_papers.py                 # venues 侦察 / 多源 search / import-cn 导入 / check-recall 校验 / 三路 snowball
    ├── register_papers.py               # 去重注册唯一 Pxxx 编号、持久化双轨评级并自动生成参考文献总目录
    ├── fetch_fulltext.py                # 合法 API/OA 全文获取瀑布流（XML 优先）
    ├── organize_raw.py                  # 01_raw/ 无损四文件夹收编 + 刷新总目录与待补清单
    ├── render_catalog.py                # 独立生成/刷新 01_raw/参考文献总目录.html
    ├── render_checklist.py              # 独立生成/刷新 01_raw/待人工下载清单.html
    ├── xml_to_md.py                     # JATS / Elsevier XML 转 Markdown，--fetch-figures 按需取图
    ├── mineru_to_md.py                  # 离线清洗 MinerU ZIP 或经授权上传 PDF
    ├── html_to_md.py                    # 全文 HTML（支持 UTF-8/GB18030）清洗转 Markdown + 反爬页拦截
    ├── add_anchors.py                   # 逐段注入可追溯锚点 [P001-pY-sZ]
    ├── paper_check.py                   # 只读检查改稿差异和原文段落锚点
    ├── render_citations.py              # 校验零悬空引用与零 GAP，自动渲染 numeric / apa 正式终稿
    ├── fetch_geo.py                     # Fail-Fast NCBI GEO（matrix/suppl）下载脚本
    └── dump_audit_summary.py            # .h5ad 稀疏安全客观摘要导出脚本（供双盲审计）
```

---

## 合规与伦理说明

- 全文获取使用 Europe PMC、OpenAlex、Unpaywall 和出版商授权接口。可选原图下载会访问 PMC 文章页、图片分发站点或出版商的图片接口。`mineru_to_md.py --pdf` 和 `--in-dir` 会上传 PDF，离线处理已有解析包请用 `--from-zip`。
- 付费文献与国内数据库（知网/万方）题录或全文请仅在您拥有合法机构/个人访问权限的前提下获取与使用。

## License

本仓库原创代码与文档使用 [MIT](./LICENSE)。研笺 EXE 包含 Microsoft WebView2 SDK 运行库，相关许可见「关于 → 第三方许可」和整套 ZIP 中的 `THIRD-PARTY-NOTICES.txt`。
