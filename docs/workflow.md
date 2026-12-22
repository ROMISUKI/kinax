# 从一批论文到一份可回查的稿件

[返回 KINAX](../README.md) · [安装](../INSTALL.md)

## 从哪里开始

| 手头已有的材料 | 下一步 |
| --- | --- |
| 一个问题或一批题录 | [检索与原文准备](literature-search.md)，记录范围和明确的排除理由 |
| 多篇可读的全文 | [研究综合](research-synthesis.md)，用矩阵比较，先确认大纲 |
| 确认过的大纲 | [学术写作](academic-writing.md)，逐节回到原文 |
| 一篇现成稿件 | 直接[独立审稿](academic-review.md)、[润色](academic-editing.md)或[核实事实](fact-check.md) |
| 课题文件夹 | 让 Agent 先读 `AGENTS.md` 和 `STATUS.md`，从上次停下的位置继续 |
| 一条 EMA 批注 | 把 EMA 生成的任务指令交给 Agent，回到[审阅台](../ema/README.md)检查建议 |

医学问题按需叠加[生物医学](biomed.md)规范。正式[系统评价](meta-analysis.md)先做方案，已有[公开数据分析](bioinformatics.md)则从数据来源和检查点开始。

## 工作流总览

```mermaid
flowchart TD
    S1["1 · 检索、筛选与全文获取"] --> S2["2 · 整理原文并标记出处"]
    S2 --> S3["3 · 文献卡片与证据矩阵"]
    S3 --> S4["4 · 用关键证据和反例检验方向，交作者确认大纲"]
    S4 -->|"缺关键文献"| S1
    S4 -->|"确认后"| S5["5 · 分节回读与写作"]
    S5 --> R["5.5 · 独立审稿、逐条回应，按需润色"]
    R --> S6["6 · 集中回源，生成 final.md"]
    S6 -->|"需要排版"| P["按目标模板制作排版稿"]
```

`06_draft/merged.md` 保留段落出处，供审阅和回查。`07_final/final.md` 是带正式引文和参考文献的 **Markdown 内容定稿**。需要 LaTeX 或投稿 PDF 时，另按模板整理 `.tex` 并编译。[核查与排版交接](fact-check.md#从内容稿到排版稿)

## 多 Agent / 跨工具协作模式（可选进阶）

### 段小段的用法

我做百篇级中英文综述时，用 **Google Antigravity（AGY）做主控**，搭配 **Codex CLI** 分批抽卡、独立核查。拿抽卡来说，我让 AGY 先读几篇代表作，定好每张卡要回答的问题；再按每批 15～20 篇分给 CLI，各批只写自己的 `03_cards/Pxxx.md`。最后由 AGY 汇总证据矩阵，和我确认大纲，逐节回读原文写稿。这样几个任务同时跑，也不会抢着改同一张表。

**工具随你换，交接材料按角色给。** 只有一个 Agent 也可以：把进度记在 `STATUS.md`，分批做完抽卡，再为审稿和核查分别开干净会话。`AGENTS.md` 记录课题规则，`meta.json` 管论文编号，换工具也能接着做。仓库里的 Python 脚本可以独立运行，无需安装 AGY 或 Codex CLI。

| 角色 | 先看什么 | 交回什么 |
| :--- | :--- | :--- |
| 主控与作者 | 课题规则、证据矩阵、确认过的大纲和本节原文 | 分节稿和合稿；回源核实审查意见，记录取舍理由 |
| 写作审稿人（Stage 5.5） | 首读完整稿件和附件；复读补大纲、矩阵、文献目录和原文入口，可自行选取反例 | 主线、贡献和推理问题。主控在 `06_draft/writing_review.md` 保留原话、按编号回应 |
| 事实核查员（Stage 6） | 另起独立会话，先列风险再接收疑点，核对修订稿和原文 | 有原文位置的判断。主控把移交编号和处理结果记入 `06_draft/audit_report.md` |

在[这次英文综述的审稿记录](examples/english-review.md)里，可以看到主控怎样处理两种意见：一条让正文多报了一个成功率，另一条经回查原文，保留了稿件中与证据矩阵不同的解释。

### 按成稿语言加载

| 任务 | 中文稿 | 英文稿 |
| :--- | :--- | :--- |
| [独立整稿审稿](../skills/kinax/references/writing-review.md) | [主线、读者判断与中文学术表达](../skills/kinax/references/review/zh.md) | [贡献、论证、比较关系与证据动词](../skills/kinax/references/review/en.md) |
| [语言润色与体检](../skills/kinax/references/academic-deai-polish.md) | [中文语序、指代、翻译腔](../skills/kinax/references/polish/zh.md) | [限定范围、时态、作者与期刊风格](../skills/kinax/references/polish/en.md) |

双语摘要或双语稿分区评阅，再对照两版的研究目的、条件、数字、方向和结论强度。语言指南随仓库提供。
