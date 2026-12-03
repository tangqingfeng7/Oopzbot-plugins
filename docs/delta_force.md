# 三角洲行动 (`delta_force`)

提供三角洲行动账号扫码绑定、战绩/资产/藏品海报卡片渲染、每日密码自动推送、特勤处制造完成提醒等功能。

### 常用命令

- `/df` 或 `@bot 三角洲`：查看子命令帮助（含扫码登录、战绩查询、资产、特勤处状态、订阅每日密码与特勤处完成推送等）

### 配置项

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `enabled` | 是否启用插件 | `false` |
| `api_key` | 三角洲后端 API Key（必填） | `""` |
| `client_id` | 三角洲后端 Client ID（必填） | `""` |
| `api_mode` | 接口路由模式（`auto` 自动故障切换） | `"auto"` |
| `base_urls` | 后端接口地址列表 | 内置 3 条默认节点 |
| `login_delivery_mode` | 二维码投递方式：`private_message`（私信）或 `temp_channel`（仅本人可见临时频道） | `"private_message"` |
| `daily_keyword_push_time` | 每日密码定时推送时间（`HH:MM`） | `"08:00"` |
| `place_push_interval_sec` | 特勤处制造完成轮询间隔（秒） | `60` |
| `temp_dir` | 二维码与渲染临时目录 | `"data/delta_force"` |

### 注意事项

- 二维码只通过私密通道（私信或受限临时频道）投递，投递失败会中止登录并自动清理，不会发到公屏。
- 海报截图需要运行环境已安装可用的 Playwright Chromium。
