# 事实核查

[KINAX 首页](../README.md) · [执行规则](../skills/kinax/modules/fact-check.md) · [核查标准](../skills/kinax/references/fact-check-rubric.md)

可以只核一处表述，也可以在成稿前核整篇。最少要有待核论断和可回读的来源。完整课题还需同版合稿、证据矩阵、`meta.json` 和带锚点原文。

> 核查全文数据与引用。先独立列风险，再看已有疑点。相同指标先对齐统计口径，冲突时逐项给出原文位置和判断。

## 哪些检查由谁来做

- **程序定位**：检查题录是否已登记、锚点格式是否有效、原文段末标记是否唯一，找出未解决的证据缺口。前后版本的修改差异用[文本对照](academic-editing.md)另查。
- **回读证据**：独立核查人先提出风险，再看程序疑点。对摘要、正文和图表中的数字，先区分研究、组别、时间点、分母、单位、统计量和调整方式。即使多个位置写法相同，也不能按出现次数裁决。
- **记录判断**：逐条列出原句、位置、来源、是否支持及理由。没有原文时标记待核。核查记录写入 `06_draft/audit_report.md`，主控回源复核并记录取舍。

## 在 EMA 中查看同稿差异

划选数值后点「数据对照」，或直接打开[全稿核对](../ema/README.md#全文数据对照)。矩阵和逐条布局可随时切换，在同一份清单中查看原句、出处、疑点和判断。只读复核任务仅包含主动勾选的材料。需要留档时，点「已记录」复制到核查笔记；独立核查人先完成自己的风险清单，再对照这些记录。

## 生成正式引用

整稿审阅与回源完成后，在 `kinax/` 目录对核实过的合稿运行一条命令：

```bash
python3 scripts/render_citations.py "<课题目录>" --input "06_draft/merged.md" --output "07_final/final.md" --style numeric
```

输出到 `07_final/` 时，渲染器检查合稿中的锚点。缺段号、找不到唯一原段、仍有缺证标记或所引题录还带有自动生成的“待补全”作者或标题时，会停止写入。缺审稿或核查记录时会提示；程序不能判断意见是否落实。若只想定位锚点问题，可单独运行 `python3 scripts/paper_check.py anchors "<课题目录>"`。

`--style apa` 可生成作者年份引用。`--verify-doi` 可另行联网核对 DOI 注册与题录。预览未完成稿时输出到 `06_draft/preview.md`，可加 `--allow-gap --no-update-meta`。保留带锚点的合稿，供 [EMA](../ema/README.md) 回查。

## 从内容稿到排版稿

`07_final/final.md` 是 Markdown 内容稿。只需要阅读、批注或复用正文时，到这里即可。交付时别漏掉相对路径引用的图片：例如 `figures/a.svg` 需随稿放在 `07_final/figures/`。渲染器只生成 Markdown 和题录，不复制附件。

需要 LaTeX 或投稿 PDF 时，把目标模板和内容稿交给 Agent，沿用现有排版工程或另建 `main.tex`，备齐图表和模板所需的文献库。按模板编译，例如在 TeX Live 中运行 `latexmk -xelatex main.tex`。检查生成的 PDF 有无缺图、未解析引文和交叉引用，再交付源文件与 PDF。EMA 可预览已有 TeX 文件；Markdown、TeX 和 PDF 之间不会自动同步。
