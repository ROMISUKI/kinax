# 事实核查 · Fact Check

独立核查人执行 [核查协议](../references/fact-check-rubric.md)，先给自己的风险清单，再接收程序疑点。只核某段或一组数字时按实际范围报告「原句、锚点和原文、判定、依据、待补材料」，不改稿、不渲染。没有课题目录时直接用所给原文对照，不伪造锚点。

同一数据反复出现时，先按研究、亚组、结局、时间点、单位、分母、统计量和校正方式分组。逐处列原值，区分四舍五入、口径差异和实际冲突，按原文及可复算结果裁决，不按出现次数投票。若仅有改稿前后两个版本，可用 `paper_check.py compare` 定位变化；这不能验证其来源。

有 EMA 全稿核对记录时，在首轮独立风险清单完成后才读。保留「程序初判、作者判断、回源依据、待办」的区别，未命中和已记录均不能视作通过。单独收到 `.yanjian/jobs/` 的复核任务则只按 [EMA 交接](../references/ema.md)处理。

仅完整课题的主控执行下列收尾步骤。

### Stage 6：冷启动独立核查、父代理主权裁决与终稿渲染
1. **事实核查与裁决**：按 [fact-check-rubric.md](../references/fact-check-rubric.md) 另起独立只读核查，逐节对照原文和 `04_matrix.md`，复核未引反例。主代理亲自回源，逐项裁决并记入 `06_draft/audit_report.md`。修复经核实成立的 BLOCK 项，清零 `[MATERIAL GAP]`，复验受影响的章节并重新合稿。
2. **程序核对与引用渲染**：本地运行 `python3 "<skill_dir>/scripts/paper_check.py" anchors "<课题目录>"`。仅退出码 0 且人工或模型回源复核完成后，才对同一份 `06_draft/merged.md` 渲染。若合稿改变须重新核对。
   ```bash
   python3 "<skill_dir>/scripts/render_citations.py" "<课题目录>" --input "06_draft/merged.md" --output "07_final/final.md" --style numeric
   ```
   （`--style` 支持 `numeric` 即 `[1]`，或 `apa` 即 `(Author, Year)`；若存在 `meta.json` 未登记的悬空编号或未清零的 `[MATERIAL GAP]`，脚本直接报错拦截；渲染成功后自动将正文已引文献回写为 `usage_status = "cited"`、提示未交代去向的已抽卡文献，并自动刷新 `01_raw/参考文献总目录.html`。）
3. **洁净交付**：`07_final/` 中只保留最终正确正文，不夹杂修订说明、核查痕迹或“已删除 X”之类的过程备注；过程变动记入 `STATUS.md` 或 `修改记录.md`。
4. **按需可选：导出给导师/合作者阅读的 PDF 参考文献包（默认不自动生成）**：若需要把参考文献原文发给导师或审稿人查阅，可在课题 `_scripts/` 临时导出独立目录（不改动 `01_raw/`）：① 读取 `meta.json` 与 `07_final/final.md` 末尾引用序 `[01]`–`[N]`，按入选/未入选分两个子目录；② 原版 PDF 无损复制并重命名为 `[引用号][重要度] Pxxx_年份_第一作者_简短标题.pdf`；③ 仅有 `.xml`/`.html` 的文献先经 `xml_to_md.py` 清洗转干净学术排版 HTML，再调用本机 Chrome/Edge `--headless=new --print-to-pdf` 批量转为可读 PDF；④ 根目录附 UTF-8-BOM Excel 对照表（`.csv`）与可点击打开 PDF 的总目录页（`.html`）。
