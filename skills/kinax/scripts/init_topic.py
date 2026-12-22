#!/usr/bin/env python3
"""Initialize a KINAX topic workspace.

Creates the standard directory layout, STATUS.md, meta.json, topic AGENTS.md,
mode-tailored 操作指南.md, and starter files without overwriting existing files
unless --force is set.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

VALID_MODES = ("report", "review", "biomed", "biomed+review", "bioinfo", "biomed+bioinfo", "meta")

SUBDIRS = (
    "01_raw",
    "01_raw/papers",
    "01_raw/manual_drop",
    "01_raw/exports",
    "01_raw/_archive",
    "02_clean_md",
    "03_cards",
    "06_draft",
    "07_final",
    "_scripts",
)

MODE_META: dict[str, dict[str, str]] = {
    "report": {
        "label": "严谨专题研究报告（report）",
        "scope": "通常 10~30 篇核心文献，优先近 2~3 年顶刊/顶会/官方白皮书（T1/T2），强调定量证据口径一致与结论可执行。",
        "stage1_tip": "重点筛选近 2~3 年高权威一手文献，淘汰二手转载与过时材料；旧文献仅作公认基准纳入。",
        "stage3_tip": "聚焦 6~7 个核心字段：核心问题、核心方案、关键定量指标与口径、适用边界、内部局限、本报告用途。",
        "stage4_tip": "按核心结论与分析维度组织大纲（执行摘要 → 现状 → 核心发现对比表 → 风险边界 → 结论建议），避免流水账。",
        "stage5_tip": "每个定量结论必须写清口径、测试条件与基线，单篇预印本须如实标注未同行评审。",
        "stage6_extra": "重点复核近 2~3 年 T1/T2 一手文献支撑度与统计口径一致性。",
    },
    "review": {
        "label": "完整严谨学术综述（review）",
        "scope": "通常 30~100+ 篇文献，兼顾奠基里程碑与近 2~3 年前沿顶刊/顶会，强调 Taxonomy 分类树与跨文献横向综合。",
        "stage1_tip": "兼顾领域经典奠基作与最新前沿文献，记录检索词、数据库与时间截点（便于写进 Introduction/Scope）。",
        "stage3_tip": "务必先统一「Taxonomy 分类标签表」再分批抽卡片，同时记录各篇的方法继承/冲突关系。",
        "stage4_tip": "必做一轮雪球补采（Snowballing）：盘点卡片里高频被引用/对比但库中缺失的关键基线文献；画出 Mermaid 分类树。",
        "stage5_tip": "围绕问题组织可比证据，可深读关键研究或跨段综合。作者自主决定结构和表达。",
        "stage6_extra": "核实检索范围、关键反例和对比口径，核对正文、对比矩阵与 Mermaid 分类树命名一致。",
    },
    "biomed": {
        "label": "正规生物医疗科研（biomed）",
        "scope": "聚焦临床/生物医学循证调研与科研写作，强制 PICO 框定、证据等级分级、偏倚风险记录与严禁跨层级外推。",
        "stage1_tip": "先在课题 `AGENTS.md` 填清 PICO；优先 PubMed / Europe PMC / Cochrane 指南、Meta、RCT 与大样本队列，记录纳入/排除计数。",
        "stage3_tip": "卡片硬字段必含：研究类型与证据等级、样本量 n 与随访期、干预 vs 对照、效应量（OR/HR/RR/95% CI/p 值）、不良事件、偏倚风险与 COI。区分未核、未报告、未测量和零事件。",
        "stage4_tip": "按临床问题、证据等级与异质性组织大纲，冲突结论优先按样本量、随访期与偏倚风险解释，不按篇数多数决。",
        "stage5_tip": "严禁把动物/体外实验直接外推为人体临床疗效；严禁把观察性队列相关性写成因果定论；按原文保留样本量、统计量和单位。",
        "stage6_extra": "逐字复核全部统计量与单位、临床外推措辞以及患者去标识化合规；涉及队列/系统综述可对照 STROBE / PRISMA 条目。",
    },
    "biomed+review": {
        "label": "大体量生物医疗循证综述（biomed+review）",
        "scope": "面向 50~200+ 篇中英文生物医疗权威文献的系统化循证综述，同时叠加 `biomed` 证据红线与 `review` 分类树/雪球补采机制。",
        "stage1_tip": "中英文统一 3 位编号 `P001` 起（用 `meta.json` 的 `lang: en/zh` 区分，绝不另起平行编号）；优先 API 拉取 PMC/Elsevier XML，再集中人工补齐中文 PDF 与付费墙文献。",
        "stage3_tip": "先由主控模型定死「生医硬字段 + 分类标签」统一 Schema，再分批抽取 `03_cards/Pxxx.md` 并汇总 `04_matrix.md`。",
        "stage4_tip": "同时输出 Mermaid 分类树（按术式/机制/证据层级）与雪球补采清单（查漏核心指南、经典里程碑 RCT 与中文共识）。",
        "stage5_tip": "严格区分人体临床证据、不同模型层级及动物/体外证据；按问题选择比较方式，论断逐句溯源。",
        "stage6_extra": "重点核查数值、统计口径、证据层级、反例与外推边界，以及分类树与矩阵一致性。",
    },
}


MODE_META["biomed+bioinfo"] = {
    **MODE_META["biomed"],
    "label": "医学证据综合与公开数据验证（biomed+bioinfo）",
    "scope": "先完成循证综合，将可检验问题与证据出处交接至 08_bioinfo/bio_anchors.md，再按生信规范独立分析。",
}
MODE_META["meta"] = {
    **MODE_META["review"],
    "label": "系统评价与 Meta 分析（meta）",
    "scope": "先填写 09_meta/protocol.md，按 modules/meta-analysis.md 复核筛选、提数和统计，按方案决定能否合并。",
    "stage1_tip": "先确定方案和结局。逐库留存检索策略、筛选日志，区分记录、报告与独立研究。",
    "stage3_tip": "用 study_id 关联同一研究的报告，在 09_meta/data/ 保存原始提数、换算、偏倚和出处。",
    "stage4_tip": "说明可比性与合并依据，复核独立研究数、模型假设和不确定性，保留三阶段审计记录。",
    "stage6_extra": "逐项复核筛选计数、研究去重、效应方向与统计输出的一致性。",
}


def write_if_needed(path: Path, content: str, force: bool) -> str:
    if path.exists() and not force:
        return "skipped"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return "written"


def build_topic_agents(title: str, mode: str) -> str:
    extra = ""
    if "biomed" in mode:
        extra = "- **PICO 界定**：P = 待填；I/E = 待填；C = 待填；O = 待填\n"
    preprint_rule = (
        "默认排除非同行评审预印本（或仅作背景追踪不作主结论）"
        if "biomed" in mode
        else "允许顶组预印本但须显式标注 `preprint`"
    )
    return (
        f"# 课题配置：{title}\n\n"
        f"- **工作模式**：`{mode}`（遵循 `kinax` 技能规范）\n"
        f"- **成品目标**：待补充（如：严谨中文专题报告 / 完整学术综述 / 循证医学综述）\n"
        "- **成稿语言**：中文 / English / 双语（独立于检索语种）；目标读者、期刊规范和作者样稿：有则记录。\n"
        f"- **引用风格**：`numeric`（可改为 `apa`）\n"
        "- **引文回源**：每次引用都用完整段落锚点。每份 Markdown 终稿由本版 KINAX 的 `render_citations.py` 从对应合稿生成，并在 `06_draft/citation_maps/` 保留同名 HTML 和 JSON。改引文回合稿重渲染。\n"
        f"{extra}"
        f"- **时间窗与语种**：时间窗 = 待填（如近 5 年 + 奠基经典）；语种 = 中英文双轨（中文核心须按中华/CSCD/北大核心对标分级，不得因缺英文摘要或低国际被引误杀）\n"
        f"- **纳入标准（Inclusion）**：待填（核心研究对象、干预/方法、主要结局或指标）\n"
        f"- **排除标准（Exclusion）**：自动剔除已撤稿/勘误/Letter/Editorial/会议摘要；待补充课题专属排除项\n"
        f"- **摘要级质量门槛**：待填（如最低证据等级、最低样本量/对照要求；{preprint_rule}）\n"
        f"- **配图偏好（可选）**：默认 Mermaid/表格；如需 AI 概念/机制示意图，请填写你可用的生图工具/模型（如内置生图工具、CLI 生图服务或 API 模型；留空则在 Stage 4 大纲关口主动询问）\n"
        f"- **专属术语与缩写**：待补充\n"
    )


def build_status(title: str, mode: str, today: str) -> str:
    return (
        f"# 课题进度交接表：{title}\n\n"
        f"- **模式**：`{mode}`\n"
        f"- **创建日期**：{today}\n"
        f"- **当前阶段**：Stage 1（收集初筛与元数据锁死）\n"
        f"- **待办与阻塞项**：请先补齐 `AGENTS.md` 纳入/排除标准，再导入文献至 `01_raw/` 并录入 `meta.json`\n\n"
        "## 阶段记录（跨会话/多工具交接）\n\n"
        "| 阶段 | 状态 | 执行工具 / 模型 | 更新时间 | 备注 |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        f"| Stage 1 初筛与元数据 | 进行中 | - | {today} | 初始化完成 |\n"
        "| Stage 2 清洗 MD 与打锚点 | 待开始 | - | - | - |\n"
        "| Stage 3 Schema 与批抽卡片 | 待开始 | - | - | - |\n"
        "| Stage 4 分类树与大纲（人工确认） | 待开始 | - | - | - |\n"
        "| Stage 5 分节回读精写 | 待开始 | - | - | - |\n"
        "| Stage 5.5 独立整稿审稿 | 待开始 | - | - | 语言、首读/复读、裁决与润色复核见 `06_draft/writing_review.md` |\n"
        "| Stage 6 集中回源与内容定稿 | 待开始 | - | - | 移交疑点及复验见 `06_draft/audit_report.md`；排版按委托记录 |\n\n"
        "## 文献筛选漏斗（PRISMA 精简流水）\n\n"
        "| 筛选环节 | 英文数量 | 中文数量 | 合计 | 关键口径 / 主要排除理由分布 |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| 1. 检索与导出原始召回（库与截点） | - | - | - | 检索库：EPMC / OpenAlex / 知网 / 万方；截点：YYYY-MM-DD |\n"
        "| 2. 去重与规则预过滤后 | - | - | - | 剔除重复、撤稿、勘误/Letter/Editorial、预印本（如适用） |\n"
        "| 3. 哨兵召回校验命中率 | - | - | - | 命中 X / Y 篇已知必引/种子文献 |\n"
        "| 4. 双轨评级摘要分诊（入选/备选/排除） | - | - | - | 排除理由：主题不符 X / 质量或样本量不足 X / 缺摘要待核 X |\n"
        "| 5. 三路引文雪球净增（共引/向前/耦合） | - | - | - | 中文 OpenAlex 映射率 X/Y |\n"
        "| 6. 最终入库 `meta.json` / 全文可得 | - | - | - | 全文可得 X 篇，待补 Y 篇 |\n\n"
        "## 文献处理状态\n\n"
        "| Paper ID | 状态 (`raw`/`md`/`anchored`/`card_done`/`excluded`) | 权威度 / 重要度 | 备注 |\n"
        "| :--- | :--- | :--- | :--- |\n"
    )


def build_meta(title: str, mode: str, today: str) -> str:
    data = {
        "topic": title,
        "mode": mode,
        "created_at": today,
        "papers": {},
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def build_matrix(mode: str) -> str:
    if "biomed" in mode:
        header = (
            "| ID | 年份 | 研究类型 | 样本量 n / 随访 | 干预 vs 对照 | 主要终点与效应量 (95% CI, p) | 安全性事件 | 偏倚风险/COI |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
        )
    elif mode in ("review", "meta"):
        header = (
            "| ID | 年份 | 分类标签 | 核心思路 | 基准/数据集 | 关键定量结果 | 核心优势 | 主要局限/代价 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
        )
    else:
        header = (
            "| ID | 年份 | 来源等级 | 核心主题/路线 | 关键指标/核心发现 | 适用条件 | 局限/备注 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
        )
    return (
        "# 全局证据对比矩阵\n\n"
        "## 本课题统一抽取 Schema\n\n"
        "- 结合代表作确认字段、单位与标签。卡片记录实际阅读范围，区分原作者自述和本次评阅推断。\n"
        "- 涉及关键分歧时并列双方锚点，分别记能否比较、解释的依据与剩余疑问。\n\n"
        "## 横向对比总表\n\n"
        f"{header}"
    )


def build_outline(title: str) -> str:
    return (
        f"# 写作大纲与缺口分析：{title}\n\n"
        "## 1. 方向判断\n\n"
        "- **目标读者与核心问题**：\n"
        "- **拟贡献与最接近的已有工作，涉及首创或空白时注明检索范围和日期**：\n"
        "- **关键原文能支持的结论与适用范围**：\n"
        "- **最强反例或替代解释的影响，是否需要收窄范围或补证**：\n\n"
        "## 2. 分类树 / 结构脉络（Taxonomy）\n\n"
        "```mermaid\n"
        "flowchart LR\n"
        "    Root[\"核心主题\"] --> A[\"分支 A\"]\n"
        "    Root --> B[\"分支 B\"]\n"
        "```\n\n"
        "## 3. 共识、分歧与缺失关键文献（Gap Check）\n\n"
        "- **主要共识**：\n"
        "- **关键分歧**：\n"
        "- **建议补采的基线/经典文献**：\n\n"
        "## 4. 章节写作蓝图（每节绑定必读原文 `paper_id`）\n\n"
        "| 章节 | 核心论点 | 绑定原文 MD (`paper_id`) | 预计篇幅 |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| 1. 引言与范围 | 待补充 | - | - |\n\n"
        "## 5. 未进正文卡片去向（不强制全引，但禁静默丢弃）\n\n"
        "> 凡已抽卡但未绑定进正文的文献，须在此交代去向并同步写入 `meta.json`（`usage_status` / `usage_note`），自动展现于 `01_raw/参考文献总目录.html`。包含重要反例或阴性结果的卡片严禁静默弃用。\n\n"
        "| Paper ID | 去向 (`appendix` 入表附录 / `superseded` 被更强覆盖 / `dropped` 复核弃用) | 具体理由（`usage_note`） |\n"
        "| :--- | :--- | :--- |\n"
        "| - | - | - |\n\n"
        "## 6. 配图规划（可选：大纲关口主动询问用户确认）\n\n"
        "> 定量数据图必须确定性绘制（表格/matplotlib/Mermaid），分类树优先 Mermaid/SVG；概念/机制/解剖示意图经用户确认后可调用你在 `AGENTS.md` 中填写的 AI 生图工具（成图存 `06_draft/figures/`，出图后须复核文字与箭头）。\n\n"
        "| 图号 | 对应章节 | 图型 (`Mermaid` / `Python数据图` / `AI概念示意图`) | 表达内容与生图工具偏好 |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| Fig 1 | 待补充 | Mermaid | 领域分类树（Taxonomy） |\n"
    )


def build_topic_guide(title: str, mode: str) -> str:
    info = MODE_META.get(mode, MODE_META["report"])
    biomed_prep = ""
    if "biomed" in mode:
        biomed_prep = (
            "- **开工前先填 PICO**：打开本目录 [AGENTS.md](./AGENTS.md)，把 `P / I(E) / C / O` 和核心缩写先写清楚，再跑检索初筛。\n"
        )
    return (
        f"# 本课题操作指南：{title}\n\n"
        f"- **当前模式**：{info['label']}\n"
        f"- **模式定位**：{info['scope']}\n"
        "- **课题目录**：本文件所在目录。下文的 `<skill_dir>` 指 `kinax` 的 `SKILL.md` 所在目录。\n"
        f"{biomed_prep}\n"
        "---\n\n"
        "## 一、目录分工速览\n\n"
        "| 路径 | 放什么 | 维护方式 |\n"
        "| :--- | :--- | :--- |\n"
        "| `AGENTS.md` / `STATUS.md` | 本课题配置与进度交接表 | 主控接续时先读，独立首读不带入 |\n"
        "| `meta.json` | 全部文献唯一真相源（`P001` 起递增） | `register_papers.py` / `fetch_fulltext.py` |\n"
        "| `01_raw/papers/` | 去重后的正式全文（`P001.xml` / `P001.pdf`） | `fetch_fulltext.py` + `organize_raw.py` |\n"
        "| `01_raw/manual_drop/` | **手动补下的 PDF 投递箱**（直接往里丢） | 丢完跑 `organize_raw.py` 自动改名归位 |\n"
        "| `01_raw/exports/` | 数据库检索导出（PubMed / 知网 / 万方 / RIS 等） | 保留供写检索方法与溯源 |\n"
        "| `01_raw/_archive/` | 历史过程日志、缓存、重复/淘汰文件（无损备份） | AI 默认忽略 |\n"
        "| `01_raw/参考文献总目录.html` | 双轨评级（`T1/T2/T3` × `S/A/B/C`）与全库筛选总览页 | `register_papers.py` / `organize_raw.py` 自动刷新 |\n"
        "| `01_raw/待人工下载清单.html` | 双击打开的一键下载与勾选进度页（大号勾选框+按重要度排序） | `fetch_fulltext.py` / `organize_raw.py` 自动刷新 |\n"
        "| `02_clean_md/` | 清洗后的原文 MD 和 `images/Pxxx/` | `xml_to_md.py`、`html_to_md.py`、`mineru_to_md.py`、`add_anchors.py` |\n"
        "| `03_cards/` + `04_matrix.md` | 单篇结构化卡片 + 全局横向对比矩阵 | 主控定 Schema → 分批抽卡 → 统一汇总矩阵 |\n"
        "| `05_outline.md` | 分类树 + 缺口清单 + 章节绑定蓝图 | **★ 唯一强制人工审改关口** |\n"
        "| `06_draft/` | `sec_XX.md`、`merged.md`、`writing_review.md`、`audit_report.md` | 作者分节精写 → 独立整稿审稿 → 另起事实核查 |\n"
        "| `06_draft/citation_maps/` | 每份 Markdown 终稿的逐处引文对照表 | 出稿时自动生成；作者可查 HTML，EMA 读取 JSON |\n"
        "| `07_final/` | `final.md` 为带正式引用的内容稿 | `render_citations.py` 渲染；按需另做投稿排版 |\n"
        "| `_scripts/` | 本课题临时脚本（不在根目录散落 `.py`） | 按需存放 |\n\n"
        "---\n\n"
        "## 二、推荐分工（支持单代理执行或多 Agent 并发接力）\n\n"
        "| 环节 | 推荐角色 | 关键注意事项 |\n"
        "| :--- | :--- | :--- |\n"
        "| 本地 Python 脚本（建目录/检索与雪球/导入/去重/拉全文/整理/转 MD/埋锚点/渲染引用） | **主控代理本地直接执行** | 零推理确定性任务，最快最稳 |\n"
        "| 定 Schema（Stage 3a）、大纲审改（Stage 4）、分节精写（Stage 5） | **强推理主控代理（父代理）** | 统筹全局与文字质量，大纲关口必须人机交互确认 |\n"
        "| 批抽结构化卡片（Stage 3b） | **分批执行（可并发派发轻量批处理子代理）** | **每批 10~20 篇**，每批只写各自 `03_cards/Pxxx.md`，全部跑完由父代理统一汇总 `04_matrix.md` 与 `STATUS.md` |\n"
        "| 独立整稿审稿（Stage 5.5） | 独立只读上下文，按成稿语言选指南 | 先读完整稿，保存第一印象后再看大纲与矩阵；主代理裁决记入 `06_draft/writing_review.md` |\n"
        "| 独立事实核查（Stage 6） | 另起只读上下文 | 逐条回源核对事实与反例，主代理裁决记入 `06_draft/audit_report.md` |\n\n"
        "---\n\n"
        "## 三、分阶段可直接复制的实操指令\n\n"
        "### Stage 1a：权威锚定 + 中英文召回 + 哨兵校验 + 双轨评级分诊 + 三路滚雪球\n"
        f"- **本模式要点**：{info['stage1_tip']}\n"
        "- **提示词示例**：\n"
        f"  > 先确认 `AGENTS.md` 中的时间窗、纳入/排除标准与摘要级质量门槛，再按 `kinax`（`{mode}` 模式）的 `search-strategy.md` 执行 Stage 1a：① 跑 `search_papers.py venues` 锁定顶刊/种子；② 跑 `search_papers.py search` 多路召回国际题录（自动规则预过滤撤稿与勘误，biomed 可加 `--exclude-preprints`），生成知网/万方检索式并等我批量导出后用 `import-cn --append` 合并入 `candidates.csv`；③ 跑 `search_papers.py check-recall` 做哨兵召回校验；④ 按双轨评级（来源权威度 `T1/T2/T3` × 课题重要度 `S/A/B/C`）与质量门槛完成摘要分诊（缺摘要不硬判 INCLUDE；父代理复核全部 MAYBE 并抽检 EXCLUDE 高被引前 10），用 `register_papers.py` 注册入 `meta.json` 并自动生成 `01_raw/参考文献总目录.html`；⑤ 跑 `search_papers.py snowball` 做向后共引 + 双轨向前施引 + 文献耦合，补筛入库并填写 `STATUS.md` 筛选漏斗表。\n\n"
        "### Stage 1b：API 瀑布流拉全文 + 人工投递收编\n"
        "- **提示词示例**：\n"
        "  > 按 Stage 1b 在本地运行 `fetch_fulltext.py --update-meta`（按 Europe PMC/PMC XML → Elsevier API → Wiley TDM → Springer OA → Unpaywall/OpenAlex 自动拉取）；未命中的自动汇总到 `01_raw/待人工下载清单.html`。\n"
        "- **手动补齐时**：双击 `01_raw/待人工下载清单.html` 在已授权网络下补齐缺失 PDF（中文优先 PDF），**全部丢进 `01_raw/manual_drop/`**，然后执行：\n"
        "  > 我已把补下的 PDF 放进 `01_raw/manual_drop/`，请运行 `organize_raw.py` 自动认领改名并归位到 `01_raw/papers/`，同时刷新 `参考文献总目录.html`、`待人工下载清单.html` 与 `STATUS.md`。\n\n"
        "### Stage 2：XML / HTML 无损转 MD + PDF 转 MD + 自动埋锚点\n"
        "- **提示词示例**：\n"
        "  > 按 Stage 2 运行 `xml_to_md.py`（按需加 `--fetch-figures`）与 `html_to_md.py`，将 XML 与全文 HTML 转为 MD。剩余纯 PDF 优先本地清洗，已有 MinerU 解析包可用 `mineru_to_md.py --from-zip`，上传云端前须有授权。最后运行 `add_anchors.py --pad 3` 注入原文锚点并更新 `STATUS.md`。\n\n"
        "### Stage 3：定 Schema → 分批抽卡片 → 汇总对比矩阵\n"
        f"- **本模式要点**：{info['stage3_tip']}\n"
        "- **第 1 步（定尺子）**：\n"
        f"  > 用户已给足研究范围时，由父代理读取 `02_clean_md/` 中最具代表性的 3~5 篇核心文献，结合本课题 `{mode}` 模式目标，自行确定文献卡片的抽取字段和填写规则（Schema）与分类标签，写入 `04_matrix.md` 顶部并更新 `STATUS.md`，随后直接执行下一步的分批抽取，无需等待用户确认。\n"
        "- **第 2 步（分批抽卡与汇总）**：\n"
        "  > 分批回读 `02_clean_md/`，抽取 `03_cards/Pxxx.md`。每条关键结论与数字附原段锚点，注明实际阅读范围，分开记录原作者自述和评阅推断。缺材料标待核，不能据摘要判定全文未报告。由主控统一汇总到 `04_matrix.md`，核对关键分歧，更新 `STATUS.md`。\n\n"
        "### Stage 4：全局统筹、缺口补采与大纲确认（★ 人工审改关口）\n"
        f"- **本模式要点**：{info['stage4_tip']}\n"
        "- **提示词示例**：\n"
        "  > 对照矩阵、关键原文和最强反例，先说明研究问题能回答到哪一步、哪些证据会改变方向。在 `05_outline.md` 写明分类树、分歧、补证选择和每节绑定的 `paper_id`。等我确认大纲再写正文。\n\n"
        "### Stage 5：分节回读原文 MD 精写草稿\n"
        f"- **本模式要点**：{info['stage5_tip']}\n"
        "- **提示词示例（每次写 1~2 节最稳）**：\n"
        "  > 按 `05_outline.md` 和 Stage 5 规则，撰写第 1 节与第 2 节至 `06_draft/sec_01.md`、`sec_02.md`。写每节前必须回读本节绑定的 `02_clean_md/Pxxx.md` 原文，每次引用都紧跟实际段落锚点，重复引用和图表也一样。勿用裸编号、反引号或手写正式引文代替；原文无法支撑处直接标 `[MATERIAL GAP]`，严禁编造。\n\n"
        "### Stage 5.5：独立整稿审稿（交给主代理，不把整段指令转给首读者）\n"
        "  > 按顺序合并分节稿为 `06_draft/merged.md`。按 `writing-review.md` 请独立审稿人首读整稿，带齐各语种摘要、图表和附录。先收回读者判断及未读范围，再补 `05_outline.md`、`04_matrix.md`、文献目录、可调阅的原文及已有刊规和样稿。保留两轮原话，在 `06_draft/writing_review.md` 按编号回应，先处理影响主线的问题。无法隔离则标待审。需要润色时另存前后快照，用 `paper_check.py compare` 对照。更新分节稿、合稿和 `STATUS.md`。\n\n"
        "### Stage 6：集中回源与内容定稿\n"
        f"- **本模式核查重点**：{info['stage6_extra']}\n"
        "  > 主控先接续整稿审稿，另起独立只读核查。按 `fact-check-rubric.md` 先收风险判断，再交带编号的疑点。对照最新版合稿、随稿附件、原文和未引反例，集中核实数字、口径、引文与推断。把逐项决定及修复结果记入 `06_draft/audit_report.md`。只复核改动及关联处；推翻核心答案才重新整稿审读。\n\n"
        "  > 解决证据缺口后，按 `modules/fact-check.md` 运行 `render_citations.py` 输出 `07_final/final.md`，自动核对锚点并生成 `06_draft/citation_maps/final.html` 和 `final.json`。各语种分别从对应合稿出稿。原文更新后用 `paper_check.py sources` 定位受影响的引用，回读确认后再出稿。需要排版时按模板编译；返修或投稿按 `references/submission.md` 核对。更新 `STATUS.md` 记录实际交付。\n"
    )


def analysis_files(root: Path, title: str, mode: str) -> dict[Path, str]:
    if mode == "meta":
        base = root / "09_meta"
        subdirs = ("screening", "data", "scripts", "figures", "audits")
        files = {
            base / "protocol.md": (
                f"# 系统评价方案：{title}\n\n"
                "## 版本、日期、注册状态与变更记录\n\n## 研究问题、设计与纳排标准\n\n"
                "## 主要结局、时间点、分析单位、效应量及方向\n\n"
                "## 偏倚评估、重复研究与多臂处理\n\n## 合并条件、模型、亚组与敏感性分析\n"
            ),
            base / "search_strategies.md": (
                "# 逐库检索记录\n\n| 数据库 | 日期 | 完整检索式及限制 | 命中 | 原始导出 |\n"
                "| --- | --- | --- | --- | --- |\n"
            ),
        }
        stages = ("方案与筛选", "提数与偏倚", "综合与报告")
    elif mode in ("bioinfo", "biomed+bioinfo"):
        base = root / "08_bioinfo"
        subdirs = ("raw_data", "scripts", "checkpoints", "audits", "figures")
        files = {
            base / "bio_anchors.md": (
                f"# 公开数据分析：{title}\n\n## 研究问题、原文位置与对照基准\n\n"
                "## 数据来源、数据集编号、样本单位、分组与排除依据\n\n"
                "## 分析范围、环境版本、检查点与裁剪理由\n"
            )
        }
        stages = ("数据与质量核查", "主要分析", "验证与报告")
    else:
        return {}
    for sub in subdirs:
        (base / sub).mkdir(parents=True, exist_ok=True)
    module = "meta-analysis" if mode == "meta" else "bioinformatics"
    files[base / "STATUS.md"] = (
        f"# {title} · {mode}\n\n按 KINAX 的 `{module}` 模块执行。"
        "每关先存盘、独立复核并裁决，再继续。\n\n"
        "| 阶段 | 状态 | 工具与版本 | 复核依据与裁决 |\n| --- | --- | --- | --- |\n"
        + "".join(f"| Gate {i} {stage} | 待开始 | - | - |\n" for i, stage in enumerate(stages, 1))
    )
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化 kinax 课题目录")
    parser.add_argument("topic_dir", help="课题目录路径")
    parser.add_argument("--title", required=True, help="课题名称")
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default="report",
        help="课题模式（默认 report）；bioinfo 只创建 08_bioinfo/",
    )
    parser.add_argument("--force", action="store_true", help="覆盖已存在的初始文件")
    args = parser.parse_args()

    root = Path(args.topic_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    files = analysis_files(root, args.title, args.mode)
    if args.mode != "bioinfo":
        for sub in SUBDIRS:
            (root / sub).mkdir(parents=True, exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        files.update({
            root / "AGENTS.md": build_topic_agents(args.title, args.mode),
            root / "STATUS.md": build_status(args.title, args.mode, today),
            root / "meta.json": build_meta(args.title, args.mode, today),
            root / "04_matrix.md": build_matrix(args.mode),
            root / "05_outline.md": build_outline(args.title),
            root / "操作指南.md": build_topic_guide(args.title, args.mode),
        })

    print(f"Topic initialized: {root} (mode={args.mode})")
    for path, content in files.items():
        status = write_if_needed(path, content, args.force)
        print(f"  [{status}] {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
