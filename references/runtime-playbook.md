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

- 笔记输出：`<output>/<note>.md`
- 截图输出：`<output>/assets/<note>/file-*.png`
- 图片链接格式固定：`![](<assets/...>)`

## 5. 清理策略

- 默认 `cleanup=always`。
- 成功/失败都清理临时媒体文件。
- 不清理最终笔记与 assets。
