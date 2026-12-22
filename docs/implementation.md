# 实现与验证

[KINAX 首页](../README.md) · [安装](../INSTALL.md) · [工作流](workflow.md) · [EMA 源码与构建](../ema/README.md#构建和验收)

## 一个入口怎样支持九个模块

[SKILL.md](../skills/kinax/SKILL.md) 是唯一注册的 Skill。`name: kinax` 与所在目录同名，`description` 列出适用任务。宿主按自己的发现机制提供技能摘要；在 OpenCode 中，模型可据此选择工具，用户也可显式提及 `@kinax`。

激活后，Agent 从入口表按任务打开 [modules/](../skills/kinax/modules) 里的规则，再按步骤选取 [references/](../skills/kinax/references) 下的规范。审稿与润色各自区分中文和英文。只做单稿润色时无需初始化课题、读检索策略或加载统计审计清单。这个选择由宿主和 Agent 执行，没有后台服务，也没有常驻模型。

| 层 | 位置 | 用途 |
| --- | --- | --- |
| 面向研究者 | [首页](../README.md)、[使用指南](workflow.md) | 按任务了解输入、过程与交付 |
| 面向 Agent | [入口](../skills/kinax/SKILL.md)、[模块](../skills/kinax/modules)、[详细规范](../skills/kinax/references) | 选择阶段、限制读写范围、约定交接 |
| 本地程序 | [Python 脚本](../skills/kinax/scripts)、[HTML 模板](../skills/kinax/assets) | 对文件做可重复的处理和检查 |
| 桌面端 | [EMA](../ema) | C# 限定写入位置并维护备份，WebView2 展示稿件、引文、批注与差异 |

## 数据如何流转

1. **注册。** [检索](../skills/kinax/scripts/search_papers.py)分开保存数据库导出、候选和滚雪球结果。[登记](../skills/kinax/scripts/register_papers.py)按 DOI、PMID、规范化标题去重，近似标题交给人复核。所有语种共用 `meta.json`。重要度与来源等级分别保存。
2. **取原文。** [全文获取](../skills/kinax/scripts/fetch_fulltext.py)依次尝试 Europe PMC / PMC、授权的出版商接口和开放获取来源。未取得的全文进入[待补清单](../skills/kinax/scripts/render_checklist.py)。[整理脚本](../skills/kinax/scripts/organize_raw.py)将补件与原有文件归位，备份留在 `_archive/`。
3. **保留位置。** [XML](../skills/kinax/scripts/xml_to_md.py)、[HTML](../skills/kinax/scripts/html_to_md.py)、[MinerU 结果包](../skills/kinax/scripts/mineru_to_md.py)分开处理。[段落锚点](../skills/kinax/scripts/add_anchors.py)把原文与卡片、矩阵、分节稿、合稿关联起来。图表需核对原图、表号和单位。
4. **核对。** [paper_check.py](../skills/kinax/scripts/paper_check.py) 的 `compare` 读取两个版本，比较数值、单位、引文和措辞；`anchors` 检查文献是否登记、原文标记是否唯一可定位。语义、可比性、证据是否充分由[独立核查与回源裁决](fact-check.md)负责。
5. **渲染。** [引用渲染](../skills/kinax/scripts/render_citations.py)输出到 `07_final/` 时，直接把待渲染文本交给 `paper_check.py` 的锚点检查函数。通过后生成数字或作者年份引用。用 `06_draft/merged.md` 重新出稿时同步清除已撤下引用的旧 `cited` 状态，保留备注并刷新[文献总目录](../skills/kinax/scripts/render_catalog.py)。对未引反例仍需说明取舍。
6. **逐处绑定。** 渲染器在每次替换时将正式引文和全部原始锚点交给[引文对照表](../skills/kinax/scripts/citation_map.py)，在 `06_draft/citation_maps/` 下按 `07_final/` 的相对路径生成 HTML 与 JSON。`kinax.citations.v1` 绑定终稿路径和原始文件 SHA-256；行列从 1 开始，去掉 BOM、统一 LF，列按 UTF-16 计。文内标签、题录和对照表共用同一套作者年份消歧结果。`locations` 中的 `line` 指建表时的段末标记，新增的 `sha256` 对应 EMA 显示的原段（统一 LF，从空行或上一段末标记后取到本标记前，去首尾空白，按 UTF-8 计算）。`recovered: true` 代表仅有补表时的基线。旧表无原段摘要时仍可定位，但不能验证出稿时原文。
7. **审阅。** EMA 读取当前稿件的表，核对版本、引文文本与位置，失效时停用旧绑定。没有对照表的旧稿仍可按合稿和题录辅助定位。局部修订写成 `request.json`，建议保存在同一任务的 `proposal.txt`。允许参考的材料与允许改动的选区分开，EMA 根据本机记录验证版本、锁定项及选区，作者确认后才写入。详见[交接协议](../skills/kinax/references/ema.md)。

研究内容保存在独立的[课题目录](../skills/kinax/references/workspace.md)。分析计划和学术判断由研究者及其授权的 Agent 负责。公开数据分析与统计合并的脚本按课题设计，分别留在 `08_bioinfo/`、`09_meta/`。独立复核须提供真正隔离的上下文。

## 单稿数据对照

- [扫描与比较](../ema/src/consistency.js)：按当前文件的 UTF-16 偏移保留原句和所在行。复用 [引文与大纲](../ema/src/core.js)，对正文、图注和简单 Markdown 表格分段取值，跳过文后题录与常见编号。研究来源、指标、统计量、组别、时点等作为候选键，观测值留作比较。缺少可识别指标或来源有歧义的记录单列。无法覆盖的结构、超过 12,000 个字符的长行和 12,000 条摘录上限会在范围内提示。
- 时间和百分比范围作为完整摘录。同指标、同单位的范围跨处比较时，下限只与下限比较，上限只与上限比较。表格区分行名，同一句或同一表行内不能区分口径的并列值不互报冲突。单处数字、引文不唯一、口径不明都不会单独生成核对任务。
- 人数比与百分比用整数交叉相乘检查显示精度。明确按人数计算时可报算术冲突；紧邻标注的分数与百分比若按普通比例算不拢而口径未明，只列「比例疑点」，需核对原文的截位或计算方式。加权、调整、特殊分母不强行复算，舍入边界放入「其他提示」。相同量纲按明确的单位表换算；P 值保留不等号；置信区间核对上下界。
- [视图与状态](../ema/src/consistency-view.js)：显式启动本机分段扫描。随文、矩阵和逐条复用同一组摘录对象，切换布局不会重扫。每次打开稿件重建状态，只将布局名写入本地偏好。作者可手工移动或拆分候选、记录判断和复制本次记录。
- [只读交接](../ema/src/Consistency.cs)：生成任务前核对原始文件和来源指纹。请求只含编号、类型、问题及勾选材料。只从同目录读取 `assessment.json`；核验任务摘要、材料编号、字段和长度。返回内容只作为文本显示，不进入局部改稿的写入函数。

## 从源码运行

下列命令从仓库根目录执行，Windows 可用 `py -3 -X utf8` 代替 `python3`。

```bash
python3 skills/kinax/scripts/setup_kinax.py --check
python3 skills/kinax/scripts/init_topic.py "../my-topic" --title "课题名称" --mode review
```

`--mode` 可选 `report`、`review`、`biomed`、`biomed+review`、`bioinfo`、`biomed+bioinfo` 或 `meta`。默认保留已有文件。切换工具时读配置与进度，继续已有任务。任何脚本都可加 `--help` 查看参数。

## 测试与打包

```bash
python3 -m unittest discover -s tests -v
node ema/tests/core.js
node ema/tests/consistency.js
```

Python 离线测试使用临时材料，涵盖安装、更新保护、课题初始化、去重与编号、原文定位、版本对照和引用渲染。Node 测试覆盖引文映射、歧义和差异重建。运行[桌面集成测试](../ema/README.md#构建和验收)还需要 Windows、WebView2、实际构建的 EXE 及文档所列依赖。

在干净的源码检出中构建并验收 EMA 后，运行 `python3 tools/package.py`。脚本从 Git 当前提交提取 Skill，附上本地 `ema/dist/` 的 EXE 与第三方声明，写出 `dist/` 中的两个 ZIP、独立 EXE 及 SHA-256 清单。课题文件、桌面测试数据与仓库外配置不属于发布包。
