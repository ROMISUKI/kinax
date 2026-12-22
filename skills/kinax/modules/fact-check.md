# 事实核查 · Fact Check

独立核查人执行 [核查协议](../references/fact-check-rubric.md)，先给自己的风险清单，再接收程序疑点。只核某段或一组数字时按实际范围报告「原句、锚点和原文、判定、依据、待补材料」，不改稿、不渲染。没有课题目录时直接用所给原文对照，不伪造锚点。

同一数据反复出现时，先按研究、亚组、结局、时间点、单位、分母、统计量和校正方式分组。逐处列原值，区分四舍五入、口径差异和实际冲突，按原文及可复算结果裁决，不按出现次数投票。若仅有改稿前后两个版本，可用 `paper_check.py compare` 定位变化；这不能验证其来源。

有 EMA 全稿核对记录时，在首轮独立风险清单完成后才读。保留「程序初判、作者判断、回源依据、待办」的区别，未命中和已记录均不能视作通过。单独收到 `.yanjian/jobs/` 的复核任务则只按 [EMA 交接](../references/ema.md)处理。

完整课题由主控执行下列收尾步骤。若作者已定稿、只委托排版，直接用指定版本做第 4 项。

### Stage 6：集中回源与内容定稿
1. **接续**：主控从 `06_draft/writing_review.md` 接手。完整课题缺[整稿审稿](academic-review.md)、有漏读或遗漏的主线意见时先补相应部分。无法独立完成则注明待审范围，只交待审稿。已有 `final.md` 时，先把仅在该稿中的作者修改同步回分节稿和合稿，保留出处。
2. **集中回源**：按[核查协议](../references/fact-check-rubric.md)另起独立只读核查，以修订后的 `06_draft/merged.md` 和随稿附件为准。先收风险清单，再交带原编号的疑点和程序差异。主控回源裁决，在 `06_draft/audit_report.md` 记下处理与复验结果。修复成立的 BLOCK、解决证据缺口，更新分节稿和合稿。后续修改只复核受影响的内容；若推翻核心答案，回到整稿审稿。
3. **生成内容稿**：对核实过的合稿执行：
   ```bash
   python3 "<skill_dir>/scripts/render_citations.py" "<课题目录>" --input "06_draft/merged.md" --output "07_final/final.md" --style numeric
   ```
   输出到 `07_final/` 时自动核对同一份文本的锚点，无需另跑 `paper_check.py anchors`。`numeric` 生成 `[1]`，`apa` 生成 `(Author, Year)`。旧稿如有差异，备份在 `06_draft/_history/`。按相对路径把随稿图片带到交付目录，核对图表、题录和未引文献去向。过程记录只写入 `STATUS.md` 等工作文件。
4. **排版按委托交付**：`07_final/final.md` 是带正式引用的 Markdown 内容稿。需要 LaTeX 或投稿 PDF 时，按同版内容与目标模板整理 `.tex`、图片及所需文献库，沿用已有工程。按模板实际编译（如 TeX Live 下 `latexmk -xelatex main.tex`），核对 PDF 的图表、引文和交叉引用后交付。仅排版不重审；若更改论断，回到对应内容处理。

按需另导出参考文献原文包：在课题 `_scripts/` 下按引用序和 `meta.json` 区分入选与未入选，复制原 PDF 或将清洗过的 XML/HTML 排版为 PDF，附 UTF-8-BOM CSV 对照表和可点击的 HTML 目录，保留 `01_raw/` 原件。
