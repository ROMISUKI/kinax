# 版本记录

## [v2.1.0 · EMA 全文数据对照](https://github.com/ROMISUKI/kinax/releases/tag/v2.1.0)

- [随文查看、全稿矩阵和逐条复核](ema/README.md#全文数据对照)共用一份清单，支持定位原句、查看来源、调整分组和记录判断。
- 新增比例复算、显示精度、常用单位、P 值和区间检查。适用于当前文件；图像内部和复杂表格需另查。
- KINAX 支持 `consistency-review` 只读任务。选择复核材料和允许改写的选区分别处理。

## [v2.0.0 · KINAX 与 EMA](https://github.com/ROMISUKI/kinax/releases/tag/v2.0.0)

- 仓库更名为 `ROMISUKI/kinax`，Skill ID 从 `research-synthesis` 改为 `kinax`。安装单位为 `skills/kinax/`。参见[迁移方法](INSTALL.md#升级与回退)。
- 九个模块共享一个按需加载入口。使用指南和 Agent 规则分别维护。安装脚本提供离线检查、冲突拦截和带备份的升级。
- 建课题命令支持 `bioinfo`、`biomed+bioinfo`、`meta`；生信和系统评价分别保存独立进度。
- Windows 审阅台更名为 **EMA · 绘马**，沿用原课题、批注与译文数据格式。提供独立 Skill 包、单文件 EXE 和整套 Windows 包。

## [v1.0.0 · Research Synthesis 与研笺](https://github.com/ROMISUKI/kinax/releases/tag/v1.0.0)

首次联合发布科研工作流和 Windows 审阅台。
