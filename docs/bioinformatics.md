# 生信分析

[KINAX 首页](../README.md) · [执行规则](../skills/kinax/modules/bioinformatics.md) · [分析规范](../skills/kinax/references/mode-bioinfo.md) · [审计协议](../skills/kinax/references/bioinfo-audit-rubric.md)

用于整理和复核公开数据二次分析。请先给出研究问题、公开数据集编号或已有文件位置、样本分组依据及要验证的判断。数据来源或样本标签无法核实时，应先解决材料缺口。

> 请先检查数据来源、分组和现有分析环境，列出能回答和不能回答的问题。把分析过程、检查点与复核记录放在独立目录。

## 工作区

单做生信分析用 `bioinfo`，只初始化 `08_bioinfo/`。先做医学文献综合再交接数据分析用 `biomed+bioinfo`。将问题、原文依据与计划写在 `bio_anchors.md`，独立进度写在 `08_bioinfo/STATUS.md`。

| 位置 | 如何使用 |
| --- | --- |
| `raw_data/` | 保留公开原始文件与来源。内置 [GEO 下载脚本](../skills/kinax/scripts/fetch_geo.py)支持先列文件再选取 |
| `scripts/`、`checkpoints/` | 按实际研究方案编写分析代码，保存环境、参数及阶段结果 |
| `audits/` | 可用[摘要脚本](../skills/kinax/scripts/dump_audit_summary.py)检查已有 `.h5ad` 文件。数据工程与方法判断分别复核 |
| `figures/` | 保存由真实结果和脚本生成的图件 |

## 需要哪些依赖

建目录和下载脚本使用 Python 标准库。读取 `.h5ad` 或运行具体分析时再配置[相应环境](configuration.md)。安装 KINAX 不会预装整套分析软件。实际分析代码、样本和结果由课题决定；下载、质控或独立审计未完成时保留当前进度与原因。
