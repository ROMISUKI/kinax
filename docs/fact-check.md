# 事实核查

[KINAX 首页](../README.md) · [执行规则](../skills/kinax/modules/fact-check.md) · [核查标准](../skills/kinax/references/fact-check-rubric.md)

可以只核一处表述，也可以在成稿前核整篇。最少要有待核论断和可回读的来源。完整课题还需同版合稿、证据矩阵、`meta.json` 和带锚点原文。

> 核查全文数据与引用。先独立列风险，再看已有疑点。相同指标先对齐统计口径，冲突时逐项给出原文位置和判断。

## 哪些检查由谁来做

- **程序定位**：检查题录是否已登记、锚点格式是否有效、原文段末标记是否唯一，找出未解决的证据缺口。前后版本的修改差异用[文本对照](academic-editing.md)另查。
- **回读证据**：独立核查人先提出风险，再看程序疑点。对摘要、正文和图表中的数字，先区分研究、组别、时间点、分母、单位、统计量和调整方式。即使多个位置写法相同，也不能按出现次数裁决。
- **记录判断**：逐条列出原句、位置、来源、是否支持及理由。没有原文时标记待核。核查记录写入 `06_draft/audit_report.md`，主控回源复核并记录取舍。

## 生成正式引用

在 `kinax/` 目录运行。先对最新版合稿核对锚点：

```bash
python3 scripts/paper_check.py anchors "<课题目录>"
```

退出码为 0、回源判断完成、证据缺口已处理后，再对**同一份**合稿运行：

```bash
python3 scripts/render_citations.py "<课题目录>" --input "06_draft/merged.md" --output "07_final/final.md" --style numeric
```

`--style apa` 可生成作者年份引用。`--verify-doi` 可另行联网核对 DOI 注册与题录。正式引用会替换正文里的段落标记，请保留带锚点的合稿，供 [EMA](../ema/README.md) 回查。
