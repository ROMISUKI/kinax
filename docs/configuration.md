# 环境与数据源

[返回 KINAX](../README.md) · [安装](../INSTALL.md)

## 环境要求与依赖

### 1. 必需环境

- **Python 3.10+**：文献整理、离线清洗、成稿核对与引用渲染使用标准库。下文 `python3` 在 Windows 可换成 `py -3`。
- **支持 `SKILL.md` 的 Agent**：也可由研究者按文档手动执行各步。独立审稿可用同一模型的新会话，具体调用方式由使用者选择。

### 2. 可选增强依赖（按需安装）

| 工具 / 库                             | 用途                                                                                                        | 是否必需                                | 安装参考                                                                                                            |
| :------------------------------------ | :---------------------------------------------------------------------------------------------------------- | :-------------------------------------- | :------------------------------------------------------------------------------------------------------------------ |
| `PyMuPDF` (`pymupdf`)             | 在 `fetch_fulltext.py` 中深度校验 PDF 页面非空，以及在 `organize_raw.py` 中从 PDF 首页自动提取 DOI 归位 | 可选（未装时自动降级为 PDF 文件头校验） | `pip install pymupdf`                                                                                             |
| **MinerU** 或 **Docling** | Stage 2 中将纯 PDF（无 XML/HTML 的文献）高保真转为保留双栏顺序、公式与三线表的 Markdown                     | 可选（仅当库中存在纯 PDF 时推荐）       | 参考 [MinerU](https://github.com/opendatalab/MinerU) / [Docling](https://github.com/docling-project/docling) 官方文档 |
| **Chrome / Edge**               | 可选：将 `01_raw` 中仅有 XML/HTML 的文献按需导出为可供导师/合作者阅读的 PDF 文献包                        | 可选                                    | 系统自带浏览器即可                                                                                                  |
| `anndata`、`numpy`、`scipy` / `scanpy` | 读取 `.h5ad` 与生信分析 | 仅生信流程按需使用 | [生信指南](../skills/kinax/references/mode-bioinfo.md) |
| R 或 Python 统计环境 | 定量合并、稳健性分析与绘图 | 仅 Meta 流程按需使用 | [Meta 指南](../skills/kinax/references/mode-meta.md) |

---

## API 与凭证配置说明

脚本支持从**系统环境变量**或仓库外的 **`~/.config/research-keys.env`** 读取凭证。仓库中只保留空白配置模板。

| 环境变量名           | 对应服务与用途                                                                | 获取门槛                                                                                                           | 是否必需           |
| :------------------- | :---------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------- | :----------------- |
| `ACADEMIC_EMAIL`   | OpenAlex Polite Pool（提速）+ Unpaywall 合法 OA PDF 检索                      | 免费，填任意本人邮箱即可                                                                                           | **强烈推荐** |
| `OPENALEX_API_KEY` | OpenAlex API 密钥（更高并发与速率配额）                                       | 免费注册 [OpenAlex](https://openalex.org/)                                                                          | 可选               |
| `ELSEVIER_API_KEY` | Elsevier ScienceDirect Full-Text API（优先拉取无损 XML 全文）                 | 免费在 [Elsevier Developer Portal](https://dev.elsevier.com/) 申请；拉全文需机构/高校订阅 IP                        | 可选               |
| `WILEY_TDM_TOKEN`  | Wiley Text and Data Mining API（合法拉取 Wiley PDF，脚本内置 ≤3 req/s 限速） | 在 [Wiley TDM](https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining) 申请；需机构/高校订阅 IP | 可选               |
| `SPRINGER_API_KEY` | Springer Nature Open Access API（拉取 JATS XML 全文）                         | 免费在 [Springer Nature API Portal](https://dev.springernature.com/) 申请                                           | 可选               |
| `MINERU_API_KEY` | MinerU 云端 PDF 解析（会上传 PDF） | [MinerU](https://mineru.net/) | 仅在线解析需要，`--from-zip` 离线可用 |

> **无密钥起步**：可先用 Europe PMC 检索并获取开放全文，或导入知网、万方题录。OpenAlex 检索和引文滚雪球受服务端配额与认证要求限制。缺失全文可通过交互式 `待人工下载清单.html` 集中补齐。

*（段小段的小建议：英文文献先走官方 API 批量找全文，剩下的和需要手动补齐的中文文献一起看 `待人工下载清单.html`，省得来回翻表格~）*

### 配置方法（二选一）

**方式 A：使用本地密钥文件（推荐，跨平台通用）**
将 Skill 目录中的 [`research-keys.env.example`](../skills/kinax/research-keys.env.example) 复制到 `~/.config/research-keys.env`（Windows 为 `%USERPROFILE%\.config\research-keys.env`）并填入自己的值：

```ini
ACADEMIC_EMAIL=your.name@example.org
OPENALEX_API_KEY=
ELSEVIER_API_KEY=
WILEY_TDM_TOKEN=
SPRINGER_API_KEY=
MINERU_API_KEY=
```

**方式 B：配置为系统环境变量**

- **Linux / macOS**：在 `~/.zshrc` 或 `~/.bashrc` 中 `export ACADEMIC_EMAIL="..."`
- **Windows (PowerShell)**：
  ```powershell
  [Environment]::SetEnvironmentVariable("ACADEMIC_EMAIL", "your.name@example.org", "User")
  ```
