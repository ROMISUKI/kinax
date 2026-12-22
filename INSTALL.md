# 安装 KINAX

[首页](README.md) · [工作流](docs/workflow.md) · [环境与可选依赖](docs/configuration.md) · [EMA 桌面版](ema/README.md)

**只需安装一个 `kinax` 文件夹。** 里面有完整的模块、规范、脚本和模板。核心脚本使用 Python 3.10+ 标准库。只用 EMA 时，直接[下载 EXE](https://github.com/ROMISUKI/kinax/releases/latest/download/EMA.exe)，无需安装 Python 或 Skill。

## 交给 Agent 安装

以下步骤供有本地文件和命令行权限的 Agent 执行。目标是让当前宿主发现一个可用的 `kinax`。

1. **确定环境。** 识别当前宿主、系统和现有技能路径。执行 `python3 --version`，Windows 可用 `py -3 --version`。需要 Python 3.10 或更高。优先使用现有解释器。只配置本次用户指定的宿主和作用域；未指定时使用当前宿主的用户级目录。
2. **查冲突。** 检查宿主能发现的项目级和用户级 `kinax`、旧 `research-synthesis` 及同名 Markdown 入口。核对来源、版本、是否为链接或受包管理器管理。已有相同版本先自检，无需重装。发现旧版、其他作者的同名技能或本机定制时，按[升级](#升级与回退)处理。
3. **取稳定版。** 通过 [GitHub Releases API](https://api.github.com/repos/ROMISUKI/kinax/releases/latest) 读取 `tag_name`，在该版本 `assets` 中按名称取 `KINAX-Skill.zip` 和 `SHA256SUMS.txt` 的 `browser_download_url`。也可在[最新发布页](https://github.com/ROMISUKI/kinax/releases/latest)下载同一版的两个附件。用 `Get-FileHash -Algorithm SHA256`、`sha256sum` 或 `shasum -a 256` 比对 ZIP 和清单中同名文件的完整摘要。校验通过后才解压到临时目录。版本或摘要不一致时停止安装。
4. **安装。** 在解压目录执行下面的命令，替换路径。`--to` 指向存放各个 Skill 的**父目录**。脚本先在临时副本做离线检查，成功后才将其放入目标目录。只安装 Skill；EMA、PDF 解析器、R 和生信环境按需单独配置。
5. **验收。** 从最终安装路径再运行 `--check`。刷新宿主的技能列表或新开会话，核对 `kinax` 的来源路径和版本。报告实际路径、版本、自检结果、能否在宿主中发现，以及还需用户完成的步骤。未能查看新会话的技能列表时，明确标注宿主发现待验证。

```bash
python3 kinax/scripts/setup_kinax.py --to "<技能父目录>"
python3 "<技能父目录>/kinax/scripts/setup_kinax.py" --check
```

Windows PowerShell 可直接把 `python3` 换成 `py -3 -X utf8`。源码检出时第一条命令的脚本路径是 `skills/kinax/scripts/setup_kinax.py`。

### 如何选安装目录

`~` 表示用户主目录。以当前宿主实际配置为准，同一作用域只选一个路径。

| 宿主 | 常用用户级目录 | 仅当前项目 |
| --- | --- | --- |
| OpenCode | `~/.config/opencode/skills`，也支持 `~/.agents/skills` | `.opencode/skills` 或 `.agents/skills` |
| Claude Code | `~/.claude/skills` | `.claude/skills` |
| Codex | `~/.agents/skills` | `.agents/skills` |
| Antigravity / AGY | 按实际版本查看已生效的技能目录，如 `~/.gemini/config/skills` 或 `~/.gemini/antigravity/skills` | 以宿主的工作区技能配置为准 |

已有自定义目录时跟随现有配置。不能识别宿主时先询问用户所用工具。没有本地文件权限的聊天客户端可以给出下面的手动步骤。

## 命令行安装

已有 Git、Node.js 和 npm 时，也可以用 Skills CLI 从 GitHub 安装当前默认分支。在目标项目中运行，按提示选择宿主：

```bash
npx skills@1.7.2 add ROMISUKI/kinax --skill kinax
```

指定 OpenCode、只在当前项目安装一份副本：

```bash
npx skills@1.7.2 add ROMISUKI/kinax --skill kinax --agent opencode --copy --yes
```

需要用户级安装可加 `--global`。以工具输出的实际位置为准，此 CLI 在 OpenCode 上可选择兼容目录 `.agents/skills`。需要固定版本时用上方的 Release ZIP。两种方式选一种。

## 手动安装

1. 下载 [KINAX-Skill.zip](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Skill.zip) 或 [KINAX-Windows.zip](https://github.com/ROMISUKI/kinax/releases/latest/download/KINAX-Windows.zip)，按上方方法[核对摘要](https://github.com/ROMISUKI/kinax/releases/latest/download/SHA256SUMS.txt)后解压。
2. 将整个 `kinax/` 目录复制到技能父目录，最终应为 `<技能父目录>/kinax/SKILL.md`。不要只复制 `SKILL.md`。Windows 包里的 `EMA.exe` 可单独放到工作区。
3. 执行 `python3 "<技能父目录>/kinax/scripts/setup_kinax.py" --check`。自检在临时目录创建课题、登记一条离线题录并生成 HTML 目录，不触碰已有课题、不需要 API 密钥。
4. 新开会话，询问「请加载 KINAX，告诉我只做独立审稿需要提供什么材料」。支持显式调用的 OpenCode 可直接输入 `@kinax`。自然语言是否自动触发由宿主与模型判断。

## 升级与回退

- **从本项目 v1 迁移**：先安装并验证 `kinax`。确认旧 `research-synthesis` 来自 `ROMISUKI` 后，将它备份到技能扫描目录之外，保留本地修改。将自己维护的调用规则中的旧 ID 改为 `kinax`，脚本路径改为新 Skill 目录下的 `scripts/`。无需重建课题或改写原文、`meta.json` 和锚点。旧版仍在[历史发布页](https://github.com/ROMISUKI/kinax/releases/tag/v1.0.0)。
- **更新 ZIP 安装**：对新解压的副本执行 `python3 kinax/scripts/setup_kinax.py --to "<技能父目录>" --backup "<同一磁盘上未占用的备份路径>"`。先检查本地改动。备份放在所有技能扫描目录之外。脚本拒绝直接覆盖、替换链接或覆盖已有备份。完成后再检查最终副本。
- **更新 CLI 安装**：沿用原安装工具和作用域更新；不要用 ZIP 覆盖链接。Git 检出按原仓库更新。需要回退时将新版移出扫描路径，恢复备份到原位并刷新宿主。
- **桌面端**：关闭旧版程序，换用新版 `EMA.exe` 打开原来的课题路径。保留 `.yanjian/`、`%LOCALAPPDATA%\YanJian` 和原稿，它们存放任务、译文、索引与撤销所需数据。

## 常见问题

| 现象 | 检查 |
| --- | --- |
| 安装后找不到 | 核对是否多套了一层文件夹、宿主是否扫描该位置、权限是否允许、是否需要重开会话 |
| 读到旧规则 | 查看项目级、用户级与共享目录是否存在同名入口，核对实际加载路径 |
| 缺少模块或模板 | 从同一版本重新获取整个 `kinax/`；保留已有副本，再运行自检 |
| 只想读稿或写批注 | 使用 [EMA](ema/README.md)，无需安装 Skill 或配置模型 |
| 需要检索全文或可选分析环境 | 见[环境与数据源](docs/configuration.md)。凭证放在环境变量或仓库外，不粘贴到安装对话中 |
