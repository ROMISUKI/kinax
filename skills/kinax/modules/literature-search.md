# 文献检索与原文准备 · Literature Search

先确认要交付检索式、候选题录、已筛文献库，还是可回读的带锚点原文。在用户要求的位置停下。
已有本地原文时复用登记信息，直接从缺少的步骤继续。先读课题规则及进度，新增题录不能覆盖既有评级。
需要检索时读 [检索策略](../references/search-strategy.md)，只清洗原文时不读检索策略。

把实际执行的数据库、检索日期与覆盖年月、检索式、语种与文献类型限制、未能检索或未取得的材料记入已有检索记录，并在 `STATUS.md` 指向它。保留最接近研究与反例的编号。检索计划不能代替执行记录；用户提供的固定文献集只能说明该集合内的情况。

### Stage 1：收集初筛（Triage）、双轨评级、唯一编号锁死与全文获取

分为两步执行，**先筛后下、API 优先、XML 优先、严禁多套编号打架**：

1. **Stage 1a（规则落盘、中英文召回、哨兵校验、双轨评级分诊与三路雪球）**（详细剧本见 [search-strategy.md](../references/search-strategy.md)）：
   - **规则落盘 + 权威侦察 + 按概念块多路召回**：开工前先在 `AGENTS.md` 填清时间窗、语种、纳入/排除标准与**摘要级最低质量门槛**，并将研究问题拆成 **3~5 个概念块（Facet，如干预/诊断/机制/安全性）**防维度偏斜；主题检索必覆盖**标题+摘要**（禁止仅搜标题）。运行 `search_papers.py venues` 锁定顶刊/种子，用 `search_papers.py search` 拉取国际带摘要题录（脚本 L0 层只做形式过滤——剔除撤稿与 Erratum/Letter/Editorial 噪声，绝不按主题词或离体标本等歧义词硬排，`biomed` 可加 `--exclude-preprints`），并将知网/万方批量导出的 `.ris`/`.txt`/`.enw`/`.csv` 经 `search_papers.py import-cn --append` 合并进 `candidates.csv`（辅以中文指南/共识文末参考文献反查补漏）：
     ```bash
     python3 "<skill_dir>/scripts/search_papers.py" venues --query "<核心词>" --out "<课题目录>/01_raw/exports/00_authority_map.md"
     python3 "<skill_dir>/scripts/search_papers.py" search "<课题目录>" --query "<检索式>" --sources epmc,openalex --out "01_raw/exports/candidates.csv" --append
     python3 "<skill_dir>/scripts/search_papers.py" import-cn "<课题目录>" --from "01_raw/exports/cnki.ris" --append --out "01_raw/exports/candidates.csv"
     python3 "<skill_dir>/scripts/search_papers.py" check-recall "<课题目录>" --from-authority-map "01_raw/exports/00_authority_map.md"
     ```
   - **哨兵检验 + 双轨评级摘要分诊 + 轻量复核**：跑完 `check-recall` 确认已知必引/种子未被检索式漏掉后，按**双轨评级**与摘要级质量门槛分诊：① **轨道 1（来源权威度 `authority`）**：`T1/T2/T3`（中文中华系列/国家级共识/卓越期刊对标 `T1`，CSCD/北大核心/CSSCI/科技核心对标 `T2`，严禁因无英文摘要或低国际被引误杀中文核心）+ `authority_reason`；② **轨道 2（课题重要度 `importance_tier`）**：`S`（核心必引）/ `A`（重点支撑）/ `B`（备选参考）/ `C`（排除）+ `importance_score`（0–100）+ `importance_reason`。缺摘要条目禁止硬判 `INCLUDE`，标 `MAYBE` 待核；百篇以上可并发分批初筛，筛完后父代理复核全部 `MAYBE` + 抽查 `EXCLUDE` 高被引前 10 篇（中文单独抽查）。全课题统一 3 位编号 `P001` 起，运行 `register_papers.py` 写入 `meta.json` 时**自动生成 `01_raw/参考文献总目录.html`**（未评级默认 `unrated` 绝不虚高为 `T1`），并填写 `STATUS.md`「文献筛选漏斗」表：
     ```bash
     python3 "<skill_dir>/scripts/register_papers.py" "<课题目录>" --from "<curated.csv>"
     ```
   - **三路引文滚雪球（共引 + 双轨向前 + 文献耦合）**：首批核心文献入 `meta.json` 后，运行 `search_papers.py snowball` 自动做向后高频共引（严格守阈值不静默绕过）+ 双轨向前施引（高被引 + 最新发表）+ 文献耦合（捞最新低被引同行文献），且自动对无 DOI 中文文献做 OpenAlex 标题回退映射（已收录中文文献均可参与共引与耦合，未收录者如实报告映射率并跳过）：
     ```bash
     python3 "<skill_dir>/scripts/search_papers.py" snowball "<课题目录>" --min-cocite 2 --forward-from-year 2021
     ```
2. **Stage 1b（标准化全文获取瀑布流 + 人工补齐收编）**：
   - 运行统一拉取脚本（自动从本机环境变量或 `~/.config/research-keys.env` 读取 `ACADEMIC_EMAIL`、`OPENALEX_API_KEY`、`ELSEVIER_API_KEY`、`WILEY_TDM_TOKEN`、`SPRINGER_API_KEY`，**严禁将密钥明文写入项目文件或日志**）：
     ```bash
     python3 "<skill_dir>/scripts/fetch_fulltext.py" "<课题目录>" --update-meta
     ```
   - 获取优先级：**Europe PMC/PMC JATS XML → Elsevier Full-Text API (XML 优先) → Wiley TDM API (PDF, ≤3 req/s) → Springer OA API → Unpaywall/OpenAlex OA PDF**。
   - **合规边界与熔断**：严禁用普通 HTTP 爬取出版社付费墙网页，严禁绕过验证码或登录墙。API 未命中的条目自动汇总至 `01_raw/待人工下载清单.html`（及 `_archive/manual_todo.ris/.csv`），由用户在已授权的机构/高校网络环境下集中下载补齐到 `01_raw/manual_drop/`（中文优先 PDF，避开原生 CAJ）。
   - **无损整理收编（固定 4 文件夹）**：每轮自动或人工补齐后，运行整理脚本将 `manual_drop/` 及散落文件按 `meta.json` 唯一编号无损归位至 `01_raw/papers/Pxxx.{xml,pdf}`，检索导出归 `01_raw/exports/`，过程日志/缓存/副本归 `01_raw/_archive/`，根目录只保留由内置模板自动刷新的 **`01_raw/参考文献总目录.html`**（`assets/catalog_template.html` + `scripts/render_catalog.py`）与 **`01_raw/待人工下载清单.html`**（`assets/pending_checklist_template.html` + `scripts/render_checklist.py`）：
     ```bash
     python3 "<skill_dir>/scripts/organize_raw.py" "<课题目录>"
     ```

### Stage 2：高保真清洗为 MD（XML → HTML → PDF）并注入原文锚点
**黄金两段式**：`01_raw/papers/` 优先存 XML、其次全文 HTML 与 PDF，但**绝不把原始 XML 或 HTML 直接喂给 AI**（标签、导航栏与 `<ref-list>` 噪音占 50%–80% Token）；`02_clean_md/` 统一转为干净 Markdown：
1. **XML 优先无损转 MD**：将 `01_raw/papers/` 下 JATS XML 与 Elsevier XML 批量转为干净 Markdown（自动剥离冗余标签与参考文献列表，保留章节层级、三线表与图注）：
   ```bash
   python3 "<skill_dir>/scripts/xml_to_md.py" --in-dir "<课题目录>/01_raw/papers" --out-dir "<课题目录>/02_clean_md"
   ```
   如需下载原图，在许可范围内加 `--fetch-figures`。原图写入 `02_clean_md/images/Pxxx/`；核查时优先读正文、表格与图注，必要时再看具体原图。已生成的 MD 默认跳过，重转前先备份手工改动。
2. **全文 HTML 清洗转 MD**：将尚无同名 MD 的全文 HTML 清洗为干净 MD（自动探测 UTF-8/GB18030 编码，自动拦截 Cloudflare/登录墙/摘要 stub 页）：
   ```bash
   python3 "<skill_dir>/scripts/html_to_md.py" --in-dir "<课题目录>/01_raw/papers" --out-dir "<课题目录>/02_clean_md"
   ```
3. **纯 PDF 转 MD**：可在本地使用 MinerU / Docling；如已有 MinerU 结果 ZIP，用下列离线命令保留表格、图注和正文图片。`--pdf` / `--in-dir` 会向 MinerU 云端上传 PDF，仅在明确获准后使用，凭证见 [配置模板](../research-keys.env.example)。
   ```bash
   python3 "<skill_dir>/scripts/mineru_to_md.py" --from-zip "<解析结果.zip>" --stem P001 --out-dir "<课题目录>/02_clean_md"
   ```
4. **统一注入可追溯锚点**（幂等，可重复运行）：
   ```bash
   python3 "<skill_dir>/scripts/add_anchors.py" "<课题目录>" --pad 3
   ```
   正文段落将获得 `[P001-p3-s2]` 或 `[P001-s2]` 锚点。

交付时列出本轮新增、去重、排除、未获全文与无法解析的数量，并交代检索日期和限制。抽卡交给研究综合模块。
