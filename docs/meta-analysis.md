# 系统评价与 Meta 分析

[KINAX 首页](../README.md) · [执行规则](../skills/kinax/modules/meta-analysis.md) · [方法规范](../skills/kinax/references/mode-meta.md) · [复核清单](../skills/kinax/references/meta-audit-rubric.md)

先明确要回答的问题、研究设计、主要结局和时间点。可以只做系统评价；能否定量合并，要看纳入研究的可比性。

> 先建立系统评价方案和筛选记录。区分发表报告与独立研究，列出合并条件；遇到口径不一致的结果先告诉我原因。

## 怎样开展

使用 `meta` 模式，文献与原文沿用原课题的 `Pxxx` 编号。`09_meta/` 保存分析过程，`STATUS.md` 单独记录三阶段进度。

| 阶段 | 交付内容 | 关键复核 |
| --- | --- | --- |
| 方案与筛选 | `protocol.md`、`search_strategies.md`、`screening/` | 方案日期、逐库检索、全文排除理由、研究和报告的对应关系 |
| 提数与偏倚 | `data/` 内的原始表、转换表及逐域判断 | 原文位置、单位、分母、离散量、效应方向、共享对照与重复队列 |
| 综合与报告 | `scripts/`、`figures/`、`audits/` | 模型适用性、依赖结构、区间、不确定性及敏感性分析 |

内置工作区、方法规范与审计清单。定量步骤根据方案选用 R 或 Python，按课题编写并运行脚本，记录版本和输入。只有报告数、没有独立研究对应关系时，先去重；不能合并时，解释原因并转为叙述性综合。注册状态以真实提交记录为准。

下一步：[学术写作](academic-writing.md) · [事实核查](fact-check.md)
