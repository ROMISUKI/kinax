<h1 align="center">KINAX</h1>

<p align="center">
  <strong>即使是神谕，也要注明出处。</strong><br>
  <em>Even an oracle must cite its sources.</em>
</p>

<p align="center">
  <a href="INSTALL.md"><strong>安装 KINAX</strong></a> ·
  <a href="docs/workflow.md">工作流指南</a> ·
  <a href="ema/README.md">EMA · 绘马</a> ·
  <a href="https://github.com/ROMISUKI/kinax/releases">下载与更新</a>
</p>

这里是段小段～

写综述时，碳基生物的并发数实在太低了。好不容易读完上百篇文献，写到一半，又得翻回去找：这个数字到底出自哪一篇？原文说的是「相关」，怎么改着改着就变成「导致」了？

我把自己整理文献、写稿和审稿的方法做成了 **KINAX**。它给你正在用的 AI Agent 提供一套科研工作流。配套的 **EMA · 绘马** 是一款 Windows 论文审阅台，让你从稿件回到原文，再逐处决定哪些修改可以写进去。两者可以单独使用，也可以共用一个课题文件夹。

## 开始使用

**把下面这段话复制给你的 Agent：**

```text
请为当前使用的 Agent 安装 KINAX 科研工作流。
读取 https://github.com/ROMISUKI/kinax/blob/main/INSTALL.md
按其中的步骤安装最新稳定版，检查已有版本与路径冲突，运行离线自检。
告诉我安装位置、版本、验证结果和怎样开始使用。
```

装好后，直接说你要做的事。只想审一份现成稿件，就把稿件交给它；准备从头写综述，就告诉它研究问题和范围。九个模块随一个 Skill 安装，按任务读取。可直接指定 `kinax`，无需记住下面的英文名称。

**手动下载**　[KINAX Skill](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Skill.zip) · [EMA.exe](https://github.com/ROMISUKI/kinax/releases/latest/download/EMA.exe) · [Windows x64 整套](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Windows.zip) · [SHA-256](https://github.com/ROMISUKI/kinax/releases/latest/download/SHA256SUMS.txt)

## 你想做什么？

点左栏看用法、所需材料和交付结果。右栏是对应的 Agent 执行规则。

| 使用指南 | 能做什么 | 实现 |
| --- | --- | --- |
| [文献检索](docs/literature-search.md) | 检索中英文题录、去重、补全文，把原文标到段落 | [Literature Search](skills/kinax/modules/literature-search.md) |
| [研究综合](docs/research-synthesis.md) | 对照多篇研究，整理共识、矛盾、缺口和报告或综述大纲 | [Research Synthesis](skills/kinax/modules/research-synthesis.md) |
| [学术写作](docs/academic-writing.md) | 按确认过的大纲分节回读原文，让论断带着出处进入草稿 | [Academic Writing](skills/kinax/modules/academic-writing.md) |
| [独立审稿](docs/academic-review.md) | 先看整稿能否讲清贡献，再对照材料找论证断点 | [Academic Review](skills/kinax/modules/academic-review.md) |
| [学术润色](docs/academic-editing.md) | 中英文分别处理，比较改稿前后的数字、单位、引文与措辞 | [Academic Editing](skills/kinax/modules/academic-editing.md) |
| [事实核查](docs/fact-check.md) | 逐项回源，检查数据口径、反例和引用，生成正式参考文献 | [Fact Check](skills/kinax/modules/fact-check.md) |
| [生物医学](docs/biomed.md) | 明确临床问题，评价证据质量、偏倚与外推边界 | [Biomed](skills/kinax/modules/biomed.md) |
| [生信分析](docs/bioinformatics.md) | 管理公开数据、分析脚本、阶段结果和独立复核 | [Bioinformatics](skills/kinax/modules/bioinformatics.md) |
| [系统评价与 Meta 分析](docs/meta-analysis.md) | 从研究方案、筛选和提数，到定量合并与复核 | [Meta Analysis](skills/kinax/modules/meta-analysis.md) |

## EMA · 绘马

*Manuscript Review Desk*

点引文看原文，划选文字写批注，把任务交给自己的 Agent。收到建议后，逐处勾选差异、预览和撤销。**允许参考整章，也可以只允许改动一句话。**

写作时，划选一个数值就能在侧栏查看同一指标的其他写法。投稿前打开[全稿核对](ema/README.md#全文数据对照)，用矩阵横看摘要、正文与表格，或逐条对读原句和出处。切换布局时，当前位置、勾选的材料与判断都跟着走。

EMA 本身不调用模型。可直接打开 Markdown 或 TeX，在本机阅读和批注。完整的引文回源需要课题中的合稿和带锚点原文。

[下载 Windows 版](https://github.com/ROMISUKI/kinax/releases/latest/download/EMA.exe) · [阅读与批注指南](ema/README.md) · [任务交接规则](skills/kinax/references/ema.md)

## 写作、审稿与核查

> 给作者更大的创作自由，给审查者更严格的评价标准，给客观错误设置确定性的程序检查。

一项关键研究值得单独写一段，就让它单独成段。审稿人要说清楚，漏掉哪项比较会改变结论。至于润色时把 `0.05` 改成了 `0.5`，先让程序找出差异。这个数字究竟能不能支撑结论，还得拿出原文。

[段小段的用法](docs/workflow.md#段小段的用法) · [环境与数据源](docs/configuration.md) · [实现与验证](docs/implementation.md) · [Skill 入口](skills/kinax/SKILL.md)

## 名字的来历

从 *Deus ex machina*（机械降神）取出 *ex machina*，把「エクス・マキナ」六个假名重新排列，得到 **エマ**（EMA）与 **キナクス**（KINAX）。

绘马，是人们写下愿望的木牌。在这里，你把想法写在稿边，交给自己选择的智能体。至于 *Deus* 的位置，留给你来决定。

---

段小段 · [MIT License](LICENSE) · [版本记录](CHANGELOG.md)
