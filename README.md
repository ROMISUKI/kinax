# Research Synthesis Skill

这里是段小段~

*（前排提醒：本项目不包含任何绕过付费墙、破解登录态或自动过验证码的代码）*

此skill为本人在综述文献中针对碳基生物并发数低、上下文短、幻觉严重、模型温度过高等一系列问题制作的契合自身使用需求的一个轻量级、可溯源、防幻觉的 **AI Agent 科研文献综合与写作流水线 Skill**（基于 `SKILL.md` 规范 + 纯 Python 标准库工具链）。

面向需要基于几十到上百篇中英文权威论文撰写**严谨专题报告**（`report`）、**完整学术综述**（`review`）或**生物医疗循证调研**（`biomed` / `biomed+review`）的研究者，将零散文献系统沉淀为带句级原文锚点、零悬空引用的高质量成稿。

这样的skill构筑不需要任何基础，只需要一点ideas，我相信大家也能做出来！本skill最大的贡献是用自己的经验给大家排了一丢丢的雷，同时给出一个低环境依赖的集成常见需求的易复现工具,里面存有不少我的小巧思~ 

- **如果阅读readme可以看到一些碳基生命留下的注释痕迹**（可选的部分都是精华，推荐使用！）

~~当然你也可以直接交给agent补齐所有缺失内容www~~

---

## 核心特性

- **六阶段防幻觉流水线**：规则前置落盘 → 权威锚定与中英文召回 → 哨兵召回校验 → 双轨评级摘要分诊 → 三路引文雪球 → 清洗转 MD 埋锚点 → 统一 Schema 结构化卡片与对比矩阵 → 分类树大纲（人工确认关口） → 分节回读原文精写 → 冷启动独立核查与父代理主权裁决 → 一键渲染正式引用终稿。
- **概念块（Facet）拆检索 + 中英文双轨无缝接入**：
  - 开检前将研究问题拆为 3~5 个子维度概念块（如干预/方法、诊断/评估、机制/组织学、安全性/不良事件），防检索维度偏斜；主题检索强制覆盖**标题 + 摘要**（禁止仅搜标题）。
  - 国际库支持 Europe PMC + OpenAlex 自动多路召回，脚本 L0 层**只做形式预过滤**（自动拦截已撤稿论文、Erratum/Letter/Editorial 噪声及可选预印本过滤，绝不按主题词或离体标本等歧义词一刀切判死）与近似标题去重（预印本自动优选正式版）；摘要分诊按证据语义精准排除（区分“主题无关直接排除”与“主题相关但关键边界未报标 `MAYBE`”，防误杀且防 `MAYBE` 爆炸；生医模式明确人体临床标本组织学 ≠ 动物/体外模型）。
  - 中文库支持 `import-cn` 一键解析知网（CNKI）/ 万方批量导出的 **RIS (`.ris`)、RefWorks / NoteExpress / EndNote (`.txt`/`.enw`)、GB18030/UTF-8 CSV (`.csv`)**，建立中英文期刊权威度对标体系避免中文核心被国际指标误杀，并辅以**中文指南/共识文末参考文献反查**补捞非核心目录中的高价值文献。
- **双轨评级 + 两份自动生成的交互式 HTML 面板**：
  - **轨道 1（来源权威度）**：`T1 / T2 / T3` + 依据；
  - **轨道 2（课题重要度）**：`S / A / B / C` + 0–100 评分 + 理由；
  - 每次注册、整理或渲染终稿引用后，自动在 `01_raw/` 刷新可离线双击打开的 **`参考文献总目录.html`**（全库双轨筛选总览 + **成稿去向追踪**：不强制全引所有卡片以免稀释论证，但每张已抽卡文献均交代「正文已引 / 入表附录 / 被更强覆盖 / 复核弃用」及未引用理由，防静默选择性引用）与 **`待人工下载清单.html`**（大号勾选框、开关式显眼筛选、按重要度排序、一键批量打开 DOI/PubMed/知网/万方链接）。
- **三路引文滚雪球（`snowball`）**：向后高频共引 + 双轨向前施引（高被引 + 最新发表防漏反例）+ 文献耦合（捞出零被引/低被引的最新同行论文），并对无 DOI 文献提供 OpenAlex 标题精确回退映射。
- **批判性综合写作规范 + 润色期事实冻结 + 分型配图关口**：内置按需加载的 `synthesis-writing-guide.md`，涵盖「概念矩阵读列不读行」写段法（单组 5~10 篇防堆砌）、批判性综合 7 条硬规则（含四层信息区分与证据强度措辞校准）、Miles 六类研究空白（Gap Taxonomy）+ CARS 三 Move、润色期保护事实冻结红线（更通顺的句子绝不允许悄悄变成更强的科学论断），以及 Boote & Beile 核心 5 项综述质量快检；Stage 4 大纲关口支持按图型规划配图（数据图确定性绘制、结构图优先 Mermaid/SVG、概念/机制示意图可在 `AGENTS.md` 填写个人可用生图模型或在大纲关口主动询问调用）。
- **冷启动对抗审查 + 父代理主权裁决 + DOI 真伪核验**：支持独立只读外审挑刺，但明确**父代理掌握全局终审主权**——所有外审建议须当作“待检验的问题”回源核验并逐条给出 `采纳 / 部分采纳 / 驳回` 裁决，持续分歧以父代理为准；`render_citations.py --verify-doi` 支持纯标准库联网核验 DOI Handle 注册与 Crossref 元数据一致性。
- **零强制第三方依赖**：全部 11 个核心脚本均基于 Python 3.10+ 标准库编写，跨平台支持 Windows / macOS / Linux。

---

## 工作流总览

```mermaid
flowchart TD
    S1["Stage 1a: 规则落盘 + 权威侦察 + 中英文召回<br/>哨兵校验 + 双轨评级分诊 + 三路雪球"] --> S1b["Stage 1b: 官方 API 瀑布流拉全文<br/>+ 交互式待补清单收编"]
    S1b --> S2["Stage 2: XML/HTML/PDF 清洗转 MD<br/>+ 注入 [P001-pY-sZ] 句级锚点"]
    S2 --> S3["Stage 3: 主控定 Schema + 分批抽结构化卡片<br/>+ 汇总横向证据矩阵 04_matrix.md"]
    S3 --> S4["Stage 4: 分类树 + 缺口补采 + 写作大纲<br/>05_outline.md（★ 唯一强制人工确认关口）"]
    S4 -->|"发现关键基线缺失"| S1
    S4 -->|"大纲确认通过"| S5["Stage 5: 按节回读原始 MD 精写草稿<br/>句级溯源 + 诚实标记 MATERIAL GAP"]
    S5 --> S6["Stage 6: 冷启动只读核查 + 父代理主权裁决<br/>+ 一键渲染正式引用终稿 07_final/"]
```

---

## 环境要求与依赖

### 1. 必需环境

- **Python 3.10+**：全部 11 个核心脚本仅使用 Python 标准库（`urllib`、`json`、`csv`、`xml.etree.ElementTree`、`html.parser`、`difflib` 等），**无需 `pip install` 即可直接运行核心流水线**。
- **任意支持 `SKILL.md` 规范的 AI Coding Agent / 对话式 Agent**（可单代理独立跑完，也可多 Agent 协作）。

*（这里段小段推荐多代理协作，目前的模型还有着明显的特长。可以本地搭建平台或使用cospan、pachat.ai等已有项目）*

### 2. 可选增强依赖（按需安装）

| 工具 / 库                             | 用途                                                                                                        | 是否必需                                | 安装参考                                                                                                            |
| :------------------------------------ | :---------------------------------------------------------------------------------------------------------- | :-------------------------------------- | :------------------------------------------------------------------------------------------------------------------ |
| `PyMuPDF` (`pymupdf`)             | 在 `fetch_fulltext.py` 中深度校验 PDF 页面非空，以及在 `organize_raw.py` 中从 PDF 首页自动提取 DOI 归位 | 可选（未装时自动降级为 PDF 文件头校验） | `pip install pymupdf`                                                                                             |
| **MinerU** 或 **Docling** | Stage 2 中将纯 PDF（无 XML/HTML 的文献）高保真转为保留双栏顺序、公式与三线表的 Markdown                     | 可选（仅当库中存在纯 PDF 时推荐）       | 参考 [MinerU](https://github.com/opendatalab/MinerU) / [Docling](https://github.com/docling-project/docling) 官方文档 |
| **Chrome / Edge**               | 可选：将 `01_raw` 中仅有 XML/HTML 的文献按需导出为可供导师/合作者阅读的 PDF 文献包                        | 可选                                    | 系统自带浏览器即可                                                                                                  |

---

## API 与凭证配置说明

脚本支持自动从 **系统环境变量**（Windows 用户环境变量同样自动读取，无需重启终端）或本地配置文件 **`~/.config/research-keys.env`** 读取凭证。脚本**绝不会在终端、日志或项目文件中打印任何密钥值**。

*（段小段非常推荐api抓取英文文献，安全高效零人工添加）*

| 环境变量名           | 对应服务与用途                                                                | 获取门槛                                                                                                           | 是否必需           |
| :------------------- | :---------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------- | :----------------- |
| `ACADEMIC_EMAIL`   | OpenAlex Polite Pool（提速）+ Unpaywall 合法 OA PDF 检索                      | 免费，填任意本人邮箱即可                                                                                           | **强烈推荐** |
| `OPENALEX_API_KEY` | OpenAlex API 密钥（更高并发与速率配额）                                       | 免费注册 [OpenAlex](https://openalex.org/)                                                                          | 可选               |
| `ELSEVIER_API_KEY` | Elsevier ScienceDirect Full-Text API（优先拉取无损 XML 全文）                 | 免费在 [Elsevier Developer Portal](https://dev.elsevier.com/) 申请；拉全文需机构/高校订阅 IP                        | 可选               |
| `WILEY_TDM_TOKEN`  | Wiley Text and Data Mining API（合法拉取 Wiley PDF，脚本内置 ≤3 req/s 限速） | 在 [Wiley TDM](https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining) 申请；需机构/高校订阅 IP | 可选               |
| `SPRINGER_API_KEY` | Springer Nature Open Access API（拉取 JATS XML 全文）                         | 免费在 [Springer Nature API Portal](https://dev.springernature.com/) 申请                                           | 可选               |

> **完全零 API Key 也能跑**：不配置任何商业出版社 Key 时，Stage 1a 的 **Europe PMC + OpenAlex 检索与三路雪球**、**知网/万方批量导入**以及 Stage 1b 的 **PMC/Europe PMC 免费 JATS XML 全文下载** 均可直接运行；付费墙文献会自动进入交互式 `待人工下载清单.html` 供你在已授权机构网络下补齐。

*（中文文献很多必须手动补齐，不过我制作了快捷的 html 辅助下载~）*
### 配置方法（二选一）

**方式 A：使用本地密钥文件（推荐，跨平台通用）**
将仓库根目录的 [`research-keys.env.example`](./research-keys.env.example) 复制到 `~/.config/research-keys.env`（Windows 为 `C:\Users\<你的用户名>\.config\research-keys.env`）并填入自己的值：

```ini
ACADEMIC_EMAIL=your.name@university.edu
OPENALEX_API_KEY=
ELSEVIER_API_KEY=
WILEY_TDM_TOKEN=
SPRINGER_API_KEY=
```

**方式 B：配置为系统环境变量**

- **Linux / macOS**：在 `~/.zshrc` 或 `~/.bashrc` 中 `export ACADEMIC_EMAIL="..."`
- **Windows (PowerShell)**：
  ```powershell
  [Environment]::SetEnvironmentVariable("ACADEMIC_EMAIL", "your.name@university.edu", "User")
  ```

---

## 多 Agent / 跨工具协作模式（可选进阶）

本 Skill 既可以由**单个 AI Agent 从头到尾独立跑完**，也天然适配**多 Agent / 多 CLI 工具协作**（所有进度与规则均沉淀在纯文本 `AGENTS.md`、`STATUS.md`、`meta.json` 与分节文件中，换工具零上下文损失）：

- **主控父代理（强推理模型）**：运行本地确定性 Python 脚本、制定卡片 Schema（Stage 3a）、大纲审改交互（Stage 4）、分节回读原文精写（Stage 5）、以及 Stage 6 对外审意见的独立回源裁决；
- **批处理子代理（高吞吐/性价比模型，可并发）**：在大体量文献场景下，按每批 10~20 篇并发执行摘要分诊或抽取独立卡片 `03_cards/Pxxx.md`（不碰共享矩阵文件，完成后由父代理统一聚合）；
- **冷启动外审子代理（只读、异构模型）**：在独立干净上下文中只读核查草稿与原始 MD 锚点、输出对抗式挑刺清单，交由主控父代理逐条裁决。

### 作者亲测工作流案例（Author's Setup）

在作者本人的百篇级中英文文献综述实测中，采用了 **Google Antigravity（AGY）主控 + 命令行调度 Codex CLI** 的混合模式：

- **AGY（主控父代理）**：负责直接运行所有本地 Python 脚本，与用户确定筛选标准；用户已给足研究范围时，自行确定文献卡片的抽取字段和填写规则（Schema），直接开始抽取，无需等待用户确认；大纲经用户确认后，按大纲回读清洗原文分节精写，并在核查阶段行使最终主权裁决；
- **Codex CLI（并发批处理 + 只读盲审）**：由 AGY 通过命令行异步并发派发多个任务——在卡片抽取阶段按每批 15~20 篇同时并发抽取独立卡片文件，耗时显著压缩且无文件写冲突；在终稿核查阶段以物理只读模式（`--readonly`）分节冷启动挑刺，再由 AGY 逐条回源核实并给出「采纳 / 部分采纳 / 驳回」结论。
- 实测下来，这种“主控保全局审美与主权 + CLI 子代理扛并发苦力与冷启动异构审查”的组合，在大体量文献任务中既保证了引用与数据零幻觉，又大幅降低了单会话上下文膨胀。

*(提示：该模式不绑定特定工具，你可以替换为任何自己习惯的 Agent + CLI 组合，或用单个 Agent 调用子代理甚至完全单线程分步执行。)*

---

## 安装与快速开始

### 1. 安装 Skill

将本仓库克隆或复制到你的 AI Agent 技能目录（例如 `~/.gemini/config/skills/research-synthesis`、`~/.claude/skills/research-synthesis` 或任意工作区 `skills/research-synthesis`）：

```bash
git clone https://github.com/ROMISUKI/research-synthesis.git research-synthesis
```

### 2. 初始化一个新课题

```bash
# 模式可选：report | review | biomed | biomed+review
python3 scripts/init_topic.py "./my_research_topic" --title "你的课题名称" --mode review
```

初始化后会在目标目录自动生成标准文件夹、`AGENTS.md`、`STATUS.md`、`meta.json` 以及按模式定制的 `操作指南.md`。接下来只需在你的 AI Agent 中打开课题目录，让 Agent 读取 `SKILL.md` 并从 Stage 1a 开始即可。

---

## 仓库目录与脚本速查

```text
research-synthesis/
├── SKILL.md                             # Skill 核心指令规范
├── README.md                            # 项目说明、环境与 API 指南
├── research-keys.env.example            # API 凭证配置模板
├── LICENSE                              # MIT License
├── assets/
│   ├── catalog_template.html            # 01_raw/参考文献总目录.html 复用模板
│   └── pending_checklist_template.html  # 01_raw/待人工下载清单.html 复用模板
├── references/
│   ├── search-strategy.md               # Stage 1a 检索、中文导入、哨兵校验、双轨评级与三路雪球剧本
│   ├── mode-report.md                   # 模式 A：专题研究报告规范
│   ├── mode-review.md                   # 模式 B：完整学术综述规范
│   ├── mode-biomed.md                   # 模式 C：生物医疗循证科研规范
│   ├── synthesis-writing-guide.md       # Stage 5 批判性综合写作、六类 Gap 与润色事实冻结指南
│   └── fact-check-rubric.md             # Stage 6 冷启动核查与父代理主权裁决协议
└── scripts/
    ├── init_topic.py                    # 一键初始化课题目录与模板文件
    ├── search_papers.py                 # venues 侦察 / 多源 search / import-cn 导入 / check-recall 校验 / 三路 snowball
    ├── register_papers.py               # 去重注册唯一 Pxxx 编号、持久化双轨评级并自动生成参考文献总目录
    ├── fetch_fulltext.py                # 合法 API/OA 全文获取瀑布流（XML 优先）
    ├── organize_raw.py                  # 01_raw/ 无损四文件夹收编 + 刷新总目录与待补清单
    ├── render_catalog.py                # 独立生成/刷新 01_raw/参考文献总目录.html
    ├── render_checklist.py              # 独立生成/刷新 01_raw/待人工下载清单.html
    ├── xml_to_md.py                     # JATS XML / Elsevier XML 无损转干净 Markdown
    ├── html_to_md.py                    # 全文 HTML（支持 UTF-8/GB18030）清洗转 Markdown + 反爬页拦截
    ├── add_anchors.py                   # 幂等注入句级可追溯锚点 [P001-pY-sZ]
    └── render_citations.py              # 校验零悬空引用与零 GAP，自动渲染 numeric / apa 正式终稿
```

---

## 合规与伦理说明

- 本工具链所有自动拉取流程均严格使用开放或官方授权 API（Europe PMC、OpenAlex、Unpaywall、Elsevier/Wiley/Springer 官方 TDM/OA 接口），**不包含任何绕过付费墙、破解登录态或自动过验证码的代码**。
- 付费文献与国内数据库（知网/万方）题录或全文请仅在您拥有合法机构/个人访问权限的前提下获取与使用。

## License

[MIT](./LICENSE)
