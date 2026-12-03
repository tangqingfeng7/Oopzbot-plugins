# Oopzbot 官方云端插件仓库

这里是 [Oopzbot](https://github.com/tangqingfeng7/Oopzbot) 的官方插件仓库。所有业务插件按需通过 Oopzbot 管理后台「插件 → 插件市场」或频道命令 `/installplugin <插件名>` 下载到运行期的 `data/plugins/` 目录，不再打包在主仓库源码中。

## 仓库源地址

默认官方 `registry.json` 地址（主程序已内置）：

```text
https://github.com/tangqingfeng7/Oopzbot-plugins/releases/latest/download/registry.json
```

如服务器直连 GitHub 较慢，可在 Oopzbot 管理后台「插件 → 仓库源」中配置代理或 GitHub 镜像加速前缀。

## 插件清单

| 插件 ID | 名称 | 后台页面 | 简介 |
| --- | --- | --- | --- |
| `apex` | Apex 战绩查询 | 否 | Apex Legends 玩家战绩与游戏信息查询 |
| `arc_raiders` | Arc Raiders 资料库 | 否 | Arc Raiders 物品查询、活动日程与掉率卡片 |
| `daily_speech` | 每日一句 | 否 | 每日一句名言与随机语录 |
| `delta_force` | 三角洲行动 | 否 | 账号绑定、战绩卡片、每日密码与特勤处监控推送 |
| `keyword_reply` | 关键词回复 | 是 | 普通聊天消息的关键词自动回复 |
| `lol_ban` | LOL 封号查询 | 否 | 按 QQ 号查询英雄联盟封号记录 |
| `lol_fa8` | LOL FA8 战绩 | 否 | 英雄联盟召唤师战绩查询与横版战绩卡片渲染 |
| `scheduler` | 定时消息与提醒 | 是 | 管理员定时广播消息与成员倒计时提醒 |
| `screen_share` | 网页屏幕共享 | 是 | 临时网页链接发起、观看和管理声网屏幕共享 |
| `stats` | 活跃与点歌统计 | 是 | 频道消息活跃趋势、用户排行、点歌排行与最近播放 |
| `steam_price` | Steam 比价与史低监控 | 否 | Steam 历史低价查询与订阅降价提醒 (ITAD) |

## 本地构建与打包

```bash
# 1. 编译 4 个插件的动态管理后台 ESM 模块
cd admin-ui && npm install && npm run typecheck && npm run build && cd ..

# 2. 编译 screen_share 独立前端
cd plugins/screen_share/client && npm ci && npm run typecheck && npm run build && cd ../../..

# 3. 打包所有插件 zip 并生成 dist/registry.json
python scripts/build_registry.py --bot-repo ../bot
```

## 动态后台前端说明

带管理后台页面的插件在 `plugins/<id>/admin_ui/index.tsx` 中编写页面代码，通过 `admin-ui/build.mjs` 编译为轻量的单文件 `assets/admin/index.mjs`。运行时直接复用主后台挂载在 `window.__OOPZ_ADMIN_HOST__` 上的 React 与毛玻璃基础组件，并在插件 `AdminNavItem` 中声明：

```python
AdminNavItem(
    "keyword-reply",
    "/admin/keyword-reply",
    "关键词",
    ui_module="/admin/api/plugins/keyword_reply/ui/index.mjs",
    ui_api_version=1,
    plugin_name="keyword_reply",
    plugin_version=self.metadata.version,
)
```
