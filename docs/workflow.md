# 网课笔记流水线（当前实现）

## 1. 目标

将网课视频自动转成可复习的 Obsidian 笔记，主流程：

`视频 URL -> 下载音频/视频 -> 字幕或转写 -> LLM 结构化总结 -> 可选截图 -> Obsidian 落盘 -> 清理`

## 2. 入口与执行

CLI 入口：`main.py`

```bash
python main.py "https://www.bilibili.com/video/BVxxxx" \
  --format summary screenshot \
  --output "D:/Notes" \
  --cleanup always
```

核心编排：`scripts/note_generator.py`

## 3. 运行阶段（与状态文件一致）

状态文件：`cache/<task_id>.status.json`

1. `parsing`：解析输入与初始化配置。
2. `downloading`：下载音频（必要）。
3. `downloading_video`：下载视频（`screenshot` 或 `--vision` 才触发）。
4. `transcribing`：先尝试平台字幕，失败时 fallback 到 Whisper。
5. `summarizing`：LLM 生成“知识点导向”Markdown。
6. `postprocessing`：替换跳转标记与截图标记。
7. `saving`：写入 Obsidian。
8. `success` / `failed`：落盘最终状态。

## 4. 关键设计

### 4.1 文本优先，视觉增强可降级

- 笔记主产物始终是结构化文本。
- 视频下载或截图失败不应阻断 summary 产出。

### 4.2 截图链路

- 优先使用模型输出的 `*Screenshot-[mm:ss]*` 标记。
- 若没有标记，自动启用“回退截图”策略：从转录分段选时间点生成少量截图。
- 图片统一落到：`assets/<noteFileName>/file-YYYYMMDDHHmmssSSS.png`
- Markdown 链接格式统一：`![](<assets/...>)`（兼容空格/中文路径）。

### 4.3 清理策略

- `cleanup=always`：成功/失败都会清理临时大文件（音频、视频）。

## 5. 网络策略（B 站）

下载器支持自动网络重试与策略切换：

- `direct`：直连（禁用环境代理）。
- `proxy`：仅代理。
- `auto`：直连/代理自动回退。

相关环境变量：
- `BILI_PROXY_MODE=auto|direct|proxy`
- `BILI_PROXY_URL=http://host:port`
- `BILI_FORCE_DIRECT=true`（兼容旧键）

## 6. 输出约束（当前模板）

LLM 产物必须包含：

- `## 核心概念`
- `## 方法与步骤`
- `## 常见误区/注意事项`
- `## 实操要点`
- `## 术语与速查`
- `## AI 总结`

## 7. 失败边界与恢复

- 无法下载音频：任务失败，输出可操作报错。
- 无字幕且转写器不可用：任务失败，提示缺失依赖。
- LLM 返回空：任务失败并写状态。
- 截图失败：保留文本笔记，局部标记为截图失败，不中断主流程。

## 8. 下一阶段（规划）

- 章节语义优先截图（替代均匀抽样 fallback）。
- 笔记 profile（lecture/hands_on/exam）。
- 图文绑定从“时间点”升级为“章节锚点”。
