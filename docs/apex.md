# Apex 战绩查询 (`apex`)

查询 Apex Legends 玩家段位、击杀与常用英雄信息。

### 常用命令

- `/apex <玩家名> [平台]`
- `@bot apex <玩家名> [平台]`

支持平台：`PC`（默认）、`PS4`、`X1`。

### 配置项

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `enabled` | 是否启用插件 | `false` |
| `api_key` | Apex Legends API Key（必填，可在 https://portal.apexlegendsapi.com/ 免费申请） | `""` |
| `default_platform` | 默认查询平台 | `"PC"` |
| `proxy` | HTTP 代理地址 | `""` |
| `request_timeout_sec` | API 请求超时（秒） | `15` |
| `request_retries` | 请求失败重试次数 | `2` |
