# Skill 运行参考（执行向）

本文件用于指导 skill 在真实任务中的执行决策，不讨论方案背景。

## 1. 默认执行策略

1. 先跑 `summary` 主链路，确保文本稳定产出。
2. 仅在用户显式需要配图时启用 `screenshot`。
3. 截图失败不阻断文本；保留失败提示并继续写盘。

## 2. 网络与下载策略

- B站下载优先走 `BILI_PROXY_MODE=auto`。
- 若出现 412：
  1. 提示检查 Clash 规则 `bilibili.com/b23.tv/hdslb.com/bilivideo.com -> DIRECT`。
  2. 必要时回退 `BILI_PROXY_MODE=direct`。
- 不在代码中硬编码代理地址。

## 3. 字幕与转写策略

1. 优先平台字幕。
2. 无字幕时 fallback 到 Whisper。
3. 转写失败要给出可操作提示（缺失依赖或模型下载问题）。

## 4. 输出与路径策略

- 笔记输出：`<output>/<note_subdir>/<note>.md`
- 截图输出：`<output>/<note_subdir>/<assets_dir_name>/<note>/file-*.png`
- 图片链接格式：`![](<{assets_dir_name}/...>)`
- 若配置缺失，优先读取 `.env`；仅在未配置时回落默认目录。

## 4.1 Agent 防错执行规范

1. 先执行 `python main.py "<url>" --show-config` 确认路径和模型。
2. 不混用 shell 语法：
   - Bash 环境不要执行 PowerShell 命令（`Get-ChildItem` 等）。
   - Windows PowerShell 环境不要执行 GNU `dir /s /b` 风格参数。
3. 缺失关键配置时，先询问用户并写入 `.env` 后再运行主流程。
   - `.env` 不完整时，先按 `.env.example` 自动补齐缺失键，再写入新增值。
4. 主流程启动前输出配置摘要并按分级确认：
   - `strict`: 每次确认
   - `soft`: 关键变更时确认
   - `off`: 跳过确认（自动化专用）
5. 生成后先读输出 markdown，再确认：
   - 是否有 `## 截图一览`
   - 是否有 `![](` 图片引用
   - 引用路径对应文件真实存在

## 5. 清理策略

- 默认 `cleanup=always`。
- 成功/失败都清理临时媒体文件。
- 不清理最终笔记与 assets。
