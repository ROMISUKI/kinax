# 文献检索

[KINAX 首页](../README.md) · [配置数据源](configuration.md) · [执行规则](../skills/kinax/modules/literature-search.md)

从一个研究问题、一批题录，或已经下载的全文开始。先说清楚要停在哪里：只要检索策略、拿到候选清单、筛成文献库，还是准备好可引用的原文。

> 按我给出的范围检索中英文文献。先把候选、排除理由、缺摘要和缺全文的记录分开，暂时不写正文。

## 准备什么

- 研究问题、时间范围、语种、纳排标准。知道哪些论文一定应该找到时，提供标题、DOI 或 PMID，便于检查漏检。
- 已有的数据库导出放在 `01_raw/exports/`。支持 RIS、部分 RefWorks / NoteExpress / EndNote 文本和 CSV。保留原始导出，方便追查检索来源。
- 本人已取得的全文放进 `01_raw/manual_drop/`。登记后再整理；有歧义时核实文件和题录的对应关系。

## 如何得到文献库

1. [检索脚本](../skills/kinax/scripts/search_papers.py)可检索 Europe PMC、OpenAlex，导入中文题录，检查种子论文是否被召回，并沿引文关系补采。先看[检索策略](../skills/kinax/references/search-strategy.md)设定范围。程序做形式过滤，研究问题是否匹配要看摘要和必要的全文。
2. [登记脚本](../skills/kinax/scripts/register_papers.py)按 DOI、PMID 和规范化标题合并到 `meta.json`，分配 `P001` 起的唯一编号。来源权威度 `T1–T3` 与本课题重要度 `S/A/B/C` 分别评价。打开 `01_raw/参考文献总目录.html` 可筛选查看。
3. [全文脚本](../skills/kinax/scripts/fetch_fulltext.py)依次尝试开放全文、获得授权的出版社接口和开放获取链接。剩余条目在 `01_raw/待人工下载清单.html` 中集中处理。运行[整理脚本](../skills/kinax/scripts/organize_raw.py)归位，保留副本和过程文件。
4. 优先清洗 XML，其次是全文 HTML，再处理 PDF。核对表格、图注和页码后，[注入段落锚点](../skills/kinax/scripts/add_anchors.py)。`[P042-p4-s7]` 表示文献 P042 的页码与段落标记；没有页码的来源会用段落标记。

**交付**：题录及筛选记录、已获取与待补全文清单，按委托提供 `02_clean_md/` 中可回查的原文。数据库未覆盖、下载失败和不符合纳入标准应分别计数。

下一步：[研究综合](research-synthesis.md) · [医学证据评价](biomed.md)
