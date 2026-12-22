# EMA · 绘马 — 论文审阅台

制作 / 署名：段小段

*Manuscript Review Desk*

EMA 是 [KINAX](../README.md) 的可选 Windows 桌面工具。左栏选稿和跳转章节，中间读稿，右栏看原文、译文和批注。无需配置模型、账号或密钥。

**[下载 EMA 2.0.0（EXE）](https://github.com/ROMISUKI/kinax/releases/download/v2.0.0/EMA.exe)** · [整套 ZIP 与校验值](https://github.com/ROMISUKI/kinax/releases/tag/v2.0.0) · [交给 Agent 的任务规则](../skills/kinax/references/ema.md)

从研笺升级时，先关闭旧版，用 EMA 打开原路径下的课题。原有批注、待处理任务、译文及备份沿用下方数据位置；无需转换文件。

运行需要 Windows 10/11 x64、.NET Framework 4.8 和 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。下载 EXE 后直接运行即可。已有 Markdown 或 TeX 文件也可直接拖到 EXE 图标上；引文回源需要配套的合稿和清洗原文。

## 打开与阅读

1. 把 `EMA.exe` 放在学术工作区或课题根目录，双击即可。也可把目录拖到 EXE 图标，或点右上角「打开目录」。工作区下直接包含多个课题时，用左上角课题名切换。
2. 优先打开 `07_final/final.md`。可选 `06_draft/merged.md`、分节稿和课题内的 `.tex`。支持 UTF-8（含 BOM）。`Ctrl+F` 查找；`A−`、`A+` 调整字号；`F5` 重新读盘。
3. 点正文中的绿色引文，在右栏逐个点锚点标签。原文来自 `02_clean_md/Pxxx.md` 或同编号唯一的 `Pxxx_*.md`。点「放大」可并排读完整原文和译文，点「题录」查看作者、期刊与 DOI。

**如何判断定位是否可靠？** 合稿保留 `[P042-p4-s7]` 一类段落锚点，正式稿常只保留 `[1]`。EMA 按合稿重建数字或作者年份引用；正文相符时可按位置对应。对手工改稿、数字上标和常用 LaTeX `\cite`，结合文后题录、文献编号和句子上下文匹配。无法唯一定位时显示候选或冲突。源段落能否支持论文论断仍须阅读判断。算法不读取 Zotero、EndNote 的 Word 域，也不把参考文献号当作原文段号。

**翻译从哪来？** 有匹配的本地译文就即时显示。缺译时可以手动填写，或选「复制本段翻译任务」/「准备本稿缺失译文」，把生成的指令发给正在使用的 Agent。在 EMA 中点右侧刷新。只导出缺译的外文锚点，去重并绑定原文内容指纹；原文变动后不会套用旧译文。批量任务可分批完成，再准备一次会跳过已译段。翻译只供对照。

## 只改选区

1. 划选一段文字，点击浮出的「写批注」或按 `Ctrl+Enter`。可标注审稿意见编号，例如 `R2-3`。
2. 填写意见，例如「压缩重复表达，保留比较对象、限定条件与结论强度」。按需勾选前后文、结果、术语、指定文献段落、其他章节或全文。灰色项表示当前稿件没有识别到相应材料。
3. 保存后复制指令给 AGY、OpenCode 或其他 Agent。EMA 生成 `request.json`；Agent 在同一任务目录写 `proposal.txt`，仅包含替换文字。每条批注一个目录。也可在 EMA 里手动改稿或粘贴建议。
4. 回到「批注」，点右上角刷新，选择「待审阅」。删除为红色划线，新增为绿色。取消勾选可保留该处原文；也可选择「重提」或「驳回」。点「写入选区」后复查，再点「确认写入」。
5. 如需恢复，打开已写入的批注，点「撤销本次写入」。有多次连续改动时按逆序撤销。外部编辑导致版本冲突时，刷新并重新选段。

**两层边界**：参考材料只控制任务包中包含什么。若要在操作系统层限制外部 Agent 的访问，请让它在隔离的任务目录中工作。EMA 自己的写入范围由本机记录的版本指纹和选区决定，不接受 Agent 指定文件或写入位置。写入前后检查受检数字、常见单位/统计量、引文序列和结构标记，变化会阻断；否定、关联与因果等措辞变化须人工确认。这些检查不等价于完整的语义或全文一致性审稿。

**改哪份稿？** 改 `final.md` 不会联动合稿或 TeX。若还要重新渲染，优先修改上游稿件，再按原流程合稿、核查和渲染。看排版时选 `.tex` 主文件，点「编译预览」。使用 PATH 中的 XeLaTeX 对可信主文件运行两遍（禁用 shell-escape），预览文件写到应用数据目录。阅读模式仅简化常见标记，精确格式请看源码或 PDF。编译需要本机 TeX 环境、字体和素材；需要 BibTeX/Biber 或特殊构建步骤的模板请沿用原构建入口。

## 数据位置

| 位置 | 内容 |
| --- | --- |
| `<课题>/.yanjian/jobs/<任务号>/` | 每个任务的选区、作者意见、勾选材料或待译原文，以及 Agent 的建议 |
| `<课题>/.yanjian/zh/` | 内容指纹匹配的 UTF-8 中文译文，可随课题移动 |
| `%LOCALAPPDATA%\YanJian\projects\` | 按课题路径隔离的批注索引、原稿备份、个人译文缓存及 PDF 预览 |
| `%LOCALAPPDATA%\YanJian\browser\` | WebView2 运行数据 |

首次创建任务或手填译文时在 `.yanjian/` 放置 Git 忽略规则。任务目录可包含未发表内容；工作区自身的同步设置仍会生效。移动课题后，新路径使用独立批注索引，先处理未完成的批注再挪动目录。

## 构建和验收

项目源码使用 [MIT 许可](../LICENSE)。单文件 EXE 内嵌 WebView2 SDK 所需的三份运行库及许可，在「关于 → 第三方许可」可查看。网页资源内嵌，正常启动不开放 HTTP 服务或调试端口。

源码构建另需 Python 3.10+、Pillow、Node.js、系统 .NET Framework x64 `csc.exe`。将 [Microsoft.Web.WebView2 1.0.4314.35](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4314.35) 的官方 NuGet 包解压后，把目录交给构建脚本。不传路径时使用 `~/.nuget/packages/microsoft.web.webview2/1.0.4314.35`。脚本检查运行库和许可文件的 SHA-256。在本目录执行：

```powershell
py -3 -B -X utf8 build.py "WebView2 SDK 解压目录"
node tests/core.js
py -3 -B -X utf8 tests/desktop.py
```

构建输出 `dist/EMA.exe` 和 `dist/THIRD-PARTY-NOTICES.txt`。桌面验收另需 Playwright Python、PyMuPDF 与带中文支持的 XeLaTeX；脚本在独立 `yanjian-test-*` 目录中驱动真实 EXE，检查回源、译文更新、局部修订、回滚、保护项、冲突和 PDF 内容。不带课题参数时使用人工测试稿，不调用模型。可用 `EMA_TEST_DIR` 指定临时目录，设置 `EMA_V1_EXE` 为旧版 EXE 绝对路径可追加跨版本批注写入与撤销测试。
