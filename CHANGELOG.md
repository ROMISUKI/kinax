# 版本记录

## [v2.4.0 · 原段核对、期刊返修与 EMA 阅读主题](https://github.com/ROMISUKI/kinax/releases/tag/v2.4.0)

- [中英文整稿评阅](docs/academic-review.md)增加可验收的评语示例；[润色](docs/academic-editing.md)用改前改后的实际读法核对语义。收到外审意见后，分开检查回复内容与修订稿落实情况。
- [研究综合](docs/research-synthesis.md)区分实际阅读范围、局限来源和分歧解释。创新性主张追溯到实际检索边界与最接近的已有工作。
- [引文核对](docs/fact-check.md)支持同年重名消歧、原段变动定位和补表来源标识。EMA 仅在受影响的段落提示变化。
- 投稿前可用 `paper_check.py submission` 分区提示缩写首现与双语摘要中的数值差异。
- [EMA · 绘马](ema/README.md#阅读主题)启用黑白图标，新增青竹、墨夜、蓝图和梨木四款阅读主题。可先预览再应用，记住上次选择。

## [v2.3.0 · KINAX 引文对照表与 EMA 精确回源](https://github.com/ROMISUKI/kinax/releases/tag/v2.3.0)

- KINAX 渲染正式 Markdown 时逐处保留数字和作者年份引文对应的段落，生成[可搜索的对照表](docs/fact-check.md#生成正式引用)。同版旧稿可用 `--map-only` 补表。
- 正式出稿时，遇到裸文献编号、反引号内的编号及可识别的手写引文，会按行提示并停止写入。重复引用同一篇论文时，每处都要标明所依据的原文段落。
- EMA 读取每份终稿自己的绑定，在稿件变化后停用过期位置。仅有文献级出处的条目单独标识。
- [全稿核对](ema/README.md#全文数据对照)默认列出具体数值疑点，完整保留范围，其他数值按需查阅。

## [v2.2.0 · KINAX 整稿审阅与内容定稿](https://github.com/ROMISUKI/kinax/releases/tag/v2.2.0)

- [确认大纲](docs/research-synthesis.md)前，用关键原文、相近工作和反例判断研究问题能回答到哪一步。
- [独立审稿](docs/academic-review.md)保留两轮原始意见，按编号回应。改稿后集中核查摘要、正文、图表、结论与引文，通常只复验修改涉及的部分。
- [正式出稿](docs/fact-check.md)时自动检查段落锚点和占位题录，替换旧稿前保留副本。重新渲染合稿时，文献总目录同步撤下已删除的引用。
- `final.md` 是 Markdown 内容稿。需要 LaTeX 或投稿 PDF 时，按[排版交接](docs/fact-check.md#从内容稿到排版稿)使用目标模板。桌面端沿用 EMA v2.1.0。

## [v2.1.0 · EMA 全文数据对照](https://github.com/ROMISUKI/kinax/releases/tag/v2.1.0)

- [随文查看、全稿矩阵和逐条复核](ema/README.md#全文数据对照)共用一份清单，支持定位原句、查看来源、调整分组和记录判断。
- 新增比例复算、显示精度、常用单位、P 值和区间检查。适用于当前文件；图像内部和复杂表格需另查。
- KINAX 支持 `consistency-review` 只读任务。选择复核材料和允许改写的选区分别处理。

## [v2.0.0 · KINAX 与 EMA](https://github.com/ROMISUKI/kinax/releases/tag/v2.0.0)

- 仓库更名为 `ROMISUKI/kinax`，Skill ID 从 `research-synthesis` 改为 `kinax`。安装单位为 `skills/kinax/`。参见[迁移方法](INSTALL.md#升级与回退)。
- 九个模块共享一个按需加载入口。使用指南和 Agent 规则分别维护。安装脚本提供离线检查、冲突拦截和带备份的升级。
- 建课题命令支持 `bioinfo`、`biomed+bioinfo`、`meta`；生信和系统评价分别保存独立进度。
- Windows 审阅台更名为 **EMA · 绘马**，沿用原课题、批注与译文数据格式。提供独立 Skill 包、单文件 EXE 和整套 Windows 包。

## [v1.0.0 · Research Synthesis 与 Windows 论文审阅台](https://github.com/ROMISUKI/kinax/releases/tag/v1.0.0)

首次联合发布科研工作流和 Windows 审阅台。
