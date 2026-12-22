# 生信分析 · Bioinformatics

先看[研究设计与存盘规范](../references/mode-bioinfo.md)。新任务用 `bioinfo`，需先综合医学文献时用 `biomed+bioinfo`。已有课题只补缺少的 `08_bioinfo/` 工作区，保留原文献库。独立生信任务的进度在 `08_bioinfo/STATUS.md`，有文献课题时额外把关键交接记在课题进度中。

1. 在 `08_bioinfo/bio_anchors.md` 写明来源、研究问题、数据集和样本单位、纳排与分组依据、比较对象、预定分析及判定条件。缺数据或分组不可核实就报告阻塞。
2. 所有分析文件限定在 `08_bioinfo/`；选择适合问题的公开数据和环境。内置 [GEO 下载](../scripts/fetch_geo.py) 和[审计摘要](../scripts/dump_audit_summary.py) 脚本，先看各自 `--help`。具体分析代码、参数和版本随研究归档。不要修改 `01_raw/` 至 `07_final/`。
3. 每个阶段按[审计协议](../references/bioinfo-audit-rubric.md)分别核查数据工程和方法解释。用独立只读上下文；只有具备相应授权时才并行委派。缺独立复核或关键问题未解决时停在当前阶段，记录待办，不标通过。
4. 交付实际运行记录、可重现脚本、检查点、审核结论和适用范围。未执行的分析只能标为计划。
