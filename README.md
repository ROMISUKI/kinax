<h1 align="center">KINAX</h1>

<p align="center">
  <a href="INSTALL.md"><strong>安装 KINAX</strong></a> ·
  <a href="docs/workflow.md">工作流指南</a> ·
  <a href="docs/examples/english-review.md">英文综述实例</a> ·
  <a href="ema/README.md">EMA · 绘马</a> ·
  <a href="https://github.com/ROMISUKI/kinax/releases">下载与更新</a>
</p>

**KINAX** 是一套供 AI Agent 使用的科研工作流。你可以让 Agent 检索文献、整理证据、撰写报告或综述。已有中文或英文稿件，也可以直接让它审稿、润色或核对引文。

**EMA · 绘马** 是一款 Windows 论文审阅工具。你可以点击引文回看原文，对照摘要、正文和表格中的数据，给选中的文字写批注，逐处决定是否采纳修改建议。

两者可以单独使用，也可以共用一个课题文件夹。

**[KINAX 科研工作流使用指南（16 页）](docs/KINAX-Guide.pdf)** · [下载 PDF](https://raw.githubusercontent.com/ROMISUKI/kinax/main/docs/KINAX-Guide.pdf) · [下载 EMA 配套示例稿（ZIP）](https://raw.githubusercontent.com/ROMISUKI/kinax/main/docs/examples/EMA-Quickstart.zip)

第 3–7 页讲安装、写作和审稿，第 8–10 页用英文综述实例说明怎样核对证据。下载示例稿后，可跟着第 11–14 页在 EMA 里查引文、比数据、逐处采纳修改。第 15 页有 7 条可直接复制给 Agent 的指令。

## 开始使用

**把下面这段话复制给你的 Agent：**

```text
请为当前使用的 Agent 安装 KINAX 科研工作流。
读取 https://github.com/ROMISUKI/kinax/blob/main/INSTALL.md
按其中的步骤安装最新稳定版，检查已有版本与路径冲突，运行离线自检。
告诉我安装位置、版本、验证结果和怎样开始使用。
```

装好后，直接告诉 Agent 你的目标和已有材料。九个模块随一个 Skill 安装，Agent 按任务读取相应规则。只想用 EMA 读稿或写批注，直接下载 `EMA.exe` 即可。

**手动下载**　[KINAX Skill](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Skill.zip) · [EMA.exe](https://github.com/ROMISUKI/kinax/releases/latest/download/EMA.exe) · [Windows x64 整套](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Windows.zip) · [SHA-256](https://github.com/ROMISUKI/kinax/releases/latest/download/SHA256SUMS.txt)

## 英文综述实例：为什么同一项研究有两个成功率？

同样是 45 颗牙达到成功标准，审稿人追问：**中途改用其他方案的 19 颗牙，算进分母了吗？** 从开始治疗算，成功率是 **60.0%（45/75）**；只看完成原方案的牙，成功率是 **80.4%（45/56）**。修订稿把两个结果和各自的分母一起写进了正文和表格。

[看完整案例：82 篇文献，35 项审稿意见](docs/examples/english-review.md) · [EMA 实机截图](docs/examples/english-review.md#在-ema-里读这份定稿) · [用自己的稿件试一次](docs/examples/english-review.md#用自己的稿件试一次)

## 你想做什么？

点左栏看用法、所需材料和交付结果。右栏是对应的 Agent 执行规则。

| 使用指南 | 能做什么 | 实现 |
| --- | --- | --- |
| [文献检索](docs/literature-search.md) | 检索中英文题录、去重、补全文，把原文标到段落 | [Literature Search](skills/kinax/modules/literature-search.md) |
| [研究综合](docs/research-synthesis.md) | 对照多篇研究，整理共识、矛盾、缺口和报告或综述大纲 | [Research Synthesis](skills/kinax/modules/research-synthesis.md) |
| [学术写作](docs/academic-writing.md) | 按确认过的大纲分节回读原文，让论断带着出处进入草稿 | [Academic Writing](skills/kinax/modules/academic-writing.md) |
| [独立审稿](docs/academic-review.md) | 先盲读再核验证据；返修时逐项对照外审意见、回信和修订稿 | [Academic Review](skills/kinax/modules/academic-review.md) |
| [学术润色](docs/academic-editing.md) | 中英文分别处理，比较改稿前后的数字、单位、引文与措辞 | [Academic Editing](skills/kinax/modules/academic-editing.md) |
| [事实核查](docs/fact-check.md) | 逐项回源，检查数据口径、反例和引用，生成正式参考文献 | [Fact Check](skills/kinax/modules/fact-check.md) |
| [生物医学](docs/biomed.md) | 明确临床问题，评价证据质量、偏倚与外推边界 | [Biomed](skills/kinax/modules/biomed.md) |
| [生信分析](docs/bioinformatics.md) | 管理公开数据、分析脚本、阶段结果和独立复核 | [Bioinformatics](skills/kinax/modules/bioinformatics.md) |
| [系统评价与 Meta 分析](docs/meta-analysis.md) | 从研究方案、筛选和提数，到定量合并与复核 | [Meta Analysis](skills/kinax/modules/meta-analysis.md) |

## EMA · 绘马

*Manuscript Review Desk*

点引文看原文，划选文字写批注，把任务交给自己的 Agent。收到建议后，逐处勾选差异、预览和撤销。**允许参考整章，也可以只允许改动一句话。**

写作时，划选一个数值就能在侧栏查看同一指标的其他写法。投稿前打开[全稿核对](ema/README.md#全文数据对照)，用矩阵横看摘要、正文与表格，或逐条对读原句和出处。切换布局时，当前位置、勾选的材料与判断都跟着走。

![EMA 数据对照：英文综述中高亮的 92.8%（26/28）与右栏的比例复算提示](docs/examples/ema-ratio.png)

**这处 92.8% 该改吗？** 26 ÷ 28 换算成百分比，保留一位小数是 92.9%，但原论文的结果段确实写了 92.8%。[看原文报告值和复算值分别怎么写](docs/examples/english-review.md#核对一个百分比)。

EMA 本身不调用模型。可直接打开 Markdown 或 TeX，在本机阅读和批注。KINAX 为每份 Markdown 终稿生成[引文对照表](docs/fact-check.md#生成正式引用)，点击同一文献的不同引用，可分别回到各自绑定的原文段落。

[下载 Windows 版](https://github.com/ROMISUKI/kinax/releases/latest/download/EMA.exe) · [四款阅读主题](ema/README.md#阅读主题) · [阅读与批注指南](ema/README.md) · [任务交接规则](skills/kinax/references/ema.md)

## 更多文档

[多 Agent 协作](docs/workflow.md#段小段的用法) · [环境与数据源](docs/configuration.md) · [实现与验证](docs/implementation.md) · [Skill 入口](skills/kinax/SKILL.md)

---

段小段 · [MIT License](LICENSE) · [版本记录](CHANGELOG.md)
