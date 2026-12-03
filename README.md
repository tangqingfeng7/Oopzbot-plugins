# Oopzbot-Plugins

[Oopzbot](https://github.com/tangqingfeng7/Oopzbot) 插件市场仓库：https://github.com/tangqingfeng7/Oopzbot-plugins

索引地址（Oopzbot 已内置，无需手动添加）：

```text
https://github.com/tangqingfeng7/Oopzbot-plugins/releases/latest/download/registry.json
```

### 插件列表

1. [关键词回复 v1.0.0](plugins/keyword_reply) · [使用说明](docs/keyword_reply.md) `普通聊天消息关键词自动回复，带管理后台配置页。`
2. [定时消息与提醒 v1.0.0](plugins/scheduler) · [使用说明](docs/scheduler.md) `管理员定时广播消息与成员倒计时提醒，带管理后台页面。`
3. [活跃与点歌统计 v1.0.0](plugins/stats) · [使用说明](docs/stats.md) `频道消息活跃趋势、用户排行、点歌排行与最近播放，带后台图表页。`
4. [网页屏幕共享 v1.0.0](plugins/screen_share) · [使用说明](docs/screen_share.md) `通过临时网页链接发起、观看和管理声网屏幕共享，带后台监控页。`
5. [每日一句 v1.0.0](plugins/daily_speech) `发送每日一句名言与随机语录（/daily、/quote、@bot 每日一句），无需配置。`
6. [三角洲行动 v0.1.0](plugins/delta_force) · [使用说明](docs/delta_force.md) `账号扫码绑定、战绩海报渲染、每日密码与特勤处制造完成推送。`
7. [LOL FA8 战绩 v1.1.0](plugins/lol_fa8) · [使用说明](docs/lol_fa8.md) `英雄联盟召唤师战绩查询与横版战绩卡片渲染。`
8. [LOL 封号查询 v1.0.0](plugins/lol_ban) · [使用说明](docs/lol_ban.md) `按 QQ 号查询英雄联盟封号记录。`
9. [Steam 比价与史低监控 v2.1.0](plugins/steam_price) · [使用说明](docs/steam_price.md) `Steam 游戏历史低价查询与订阅降价自动提醒（ITAD）。`
10. [Apex 战绩查询 v1.0.0](plugins/apex) · [使用说明](docs/apex.md) `Apex Legends 玩家战绩与游戏信息查询。`
11. [Arc Raiders 资料库 v0.2.0](plugins/arc_raiders) · [使用说明](docs/arc_raiders.md) `Arc Raiders 物品查询、活动日程与掉率卡片截图。`

### 安装与使用

- **管理后台**：进入「插件 → 插件市场」，搜索并点击安装；如需配置参数，安装后在「已安装 → 配置」可视化填写并保存即可生效。
- **频道命令**（全局管理员）：
  - `/pluginmarket [关键词]` 或 `@bot 插件市场 [关键词]`：查看可安装插件
  - `/installplugin <插件ID>` 或 `@bot 安装插件 <插件ID>`：按需下载并启用
  - `/updateplugin <插件ID|all>` 或 `@bot 更新插件 <插件ID|all>`：热升级（失败自动回滚）
  - `/removeplugin <插件ID> [--purge]` 或 `@bot 删除插件 <插件ID>`：卸载删除（默认保留配置文件，加 `--purge` 一并清理）
- **下载加速**：国内服务器直连 GitHub 较慢时，可在管理后台「插件 → 仓库源」中配置代理或 GitHub 镜像加速前缀。
- **数据目录**：插件默认下载到主程序运行目录下的 `data/plugins/`，配置文件保存在 `config/plugins/<插件ID>/config.json`。

### 本地构建与打包

```bash
# 1. 编译带后台页面的 4 个插件 ESM 模块
cd admin-ui && npm install && npm run typecheck && npm run build && cd ..

# 2. 编译 screen_share 独立网页端
cd plugins/screen_share/client && npm ci && npm run typecheck && npm run build && cd ../../..

# 3. 打包所有插件 zip 并生成 dist/registry.json
python scripts/build_registry.py --bot-repo ../bot
```
