# Arc Raiders 资料库 (`arc_raiders`)

查询 Arc Raiders 物品资料、掉率数据与当前地图活动日程，默认支持直接截取中文资料卡片发图。

### 常用命令

- `/arc <物品名>` 或 `@bot arc <物品名>`：模糊搜索物品并展示资料与掉率
- `/arcevent`：查看当前中文地图活动日程

### 配置项

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `enabled` | 是否启用插件 | `false` |
| `image_mode` | 是否优先返回卡片截图（需要 Playwright Chromium） | `true` |
| `cache_ttl_sec` | 物品索引缓存秒数 | `600` |
| `max_candidates` | 模糊匹配最大候选数量 | `6` |
| `render_timeout_sec` | 截图渲染超时（秒） | `20` |
| `temp_dir` | 截图临时目录 | `"data/arc_raiders"` |
