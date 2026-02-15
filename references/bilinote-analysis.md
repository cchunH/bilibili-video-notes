# BiliNote 可借鉴分析

## 1. 可直接借鉴

- 组件分层
  - 下载器层：按平台切换 downloader。
  - 转写层：按能力切换 transcriber（whisper/groq/...）。
  - 模型层：provider + model 配置分离。
- 状态机
  - 统一状态更新，便于前端或外部轮询。
- fallback 策略
  - 字幕优先，无字幕再转写。
  - 截图失败不影响最终 Markdown。

## 2. 不建议照搬

- 前后端和数据库耦合过重，不适合 skill 最小闭环。
- 业务配置分散在 API/DB/ENV 多处，不利于脚本级复用。

## 3. 对当前 skill 的启发

- 保持“单机脚本可运行”是第一优先。
- 在脚本内保留清晰扩展点：Downloader/Transcriber/Summarizer/Sink。
- 先完成可靠主链路，再接 MCP 提升通用性。
