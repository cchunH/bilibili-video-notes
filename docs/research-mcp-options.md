# MCP 选型参考（外部能力调研）

目的：为后续解耦预留选项，不影响当前本地脚本主链路。

## 1. 候选方向

### 1.1 Obsidian 写入

- `bitbonsai/mcp-obsidian`
  - 特点：直接面向 vault 读写。
- `MarkusPfundstein/mcp-obsidian`
  - 特点：依赖 Obsidian Local REST API。

### 1.2 视频/字幕

- `adhikasp/mcp-youtube`
- `anaisbetts/mcp-youtube`
- `ZubeidHendricks/youtube-mcp-server`

特点：YouTube transcript 获取更方便，但与 B 站链路不同。

### 1.3 浏览器自动化

- `microsoft/playwright-mcp`

适用：当站点策略变化导致常规下载链路不稳时。

## 2. 集成建议（渐进式）

1. 保持当前本地 pipeline 为主（稳定优先）。
2. 若需要跨工具集成，先接入 Obsidian 写入 MCP。
3. 再按平台引入 transcript MCP，最后考虑统一路由。

## 3. 风险提示

- 外部仓库更新快，接口/许可证可能变化。
- 接入前需二次核验：活跃度、协议、维护状态。
- MCP 不应替代本地降级策略（尤其下载/转写失败路径）。
