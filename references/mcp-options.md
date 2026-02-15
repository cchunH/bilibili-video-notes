# MCP 选型建议（用于解耦）

以下是可用于“视频链接 -> 笔记输出”的 MCP 组件候选：

## 1) Obsidian 写入

- `bitbonsai/mcp-obsidian`
  - GitHub: https://github.com/bitbonsai/mcp-obsidian
  - 特点：对 vault 安全读写，适合作为最终写入节点。
- `MarkusPfundstein/mcp-obsidian`
  - GitHub: https://github.com/MarkusPfundstein/mcp-obsidian
  - 特点：依赖 Obsidian Local REST API 插件。

## 2) 视频/字幕提取

- `adhikasp/mcp-youtube`
  - GitHub: https://github.com/adhikasp/mcp-youtube
  - 特点：拉取 YouTube transcript，适合作为 Transcript Node。
- `anaisbetts/mcp-youtube`
  - GitHub: https://github.com/anaisbetts/mcp-youtube
  - 特点：基于 yt-dlp，适合作为轻量字幕入口。
- `ZubeidHendricks/youtube-mcp-server`
  - GitHub: https://github.com/ZubeidHendricks/youtube-mcp-server
  - 特点：能力更全（检索、统计、转录），但复杂度更高。

## 3) 浏览器自动化补位

- `microsoft/playwright-mcp`
  - GitHub: https://github.com/mcp/microsoft/playwright-mcp
  - 特点：当站点下载策略变化时，用于自动化登录和页面行为采集。

## 4) 组合建议

- Phase 1（当前）
  - 保持本地脚本主链路，确保可离线执行与可控稳定性。
- Phase 2
  - 接入 `mcp-obsidian` 作为写入层。
  - 接入 `mcp-youtube` 作为 YouTube transcript 快速通道。
- Phase 3
  - 用 MCP Router 统一调度 Downloader/Transcript/Sink，按平台与配置动态路由。

## 5) Provider 配置规范

建议统一配置对象：

```json
{
  "llm": {
    "provider": "openai",
    "api_key": "${OPENAI_API_KEY}",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini"
  },
  "sink": {
    "type": "obsidian",
    "vault_path": "D:/Obsidian/Vault"
  }
}
```

以上仓库信息用于方案参考，实际集成前应再次核验其最新状态与许可证。
