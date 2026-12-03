# Steam 比价与史低监控 (`steam_price`)

基于 IsThereAnyDeal (ITAD) 查询 Steam 游戏当前价格与历史最低价，支持订阅游戏并在达到目标折扣或新史低时自动推送到频道。

### 常用命令

- `/steam <游戏名>` 或 `@bot 查价 <游戏名>`：搜索并查看当前价与史低价
- `/steam watch ...` / `/steam list` / `/steam unwatch ...`：管理个人或频道降价订阅（发 `/steam` 可查看完整用法）

### 配置项

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `enabled` | 是否启用插件 | `false` |
| `api_key` | IsThereAnyDeal API Key（必填，可在 https://isthereanydeal.com/apps/my/ 免费申请） | `""` |
| `country` | 计价地区代码（ISO 3166-1 alpha-2，如 `CN`、`US`、`EU`） | `"CN"` |
| `proxy` | HTTP 代理地址，留空直连/系统代理 | `""` |
| `check_interval_sec` | 后台降价检查间隔（秒） | `1800` |
| `max_watches_per_user` | 单用户最多关注游戏数 | `20` |
| `min_discount_for_push` | 频道推送最低折扣百分比 | `50` |
