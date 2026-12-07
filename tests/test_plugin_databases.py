import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ensure_test_paths

ensure_test_paths()

from infrastructure.storage import database
from infrastructure.storage.database import (
    SCHEMA_VERSION,
    close_database,
    cn_today,
    db_connection,
    get_schema_version,
    init_database,
)
from plugins.scheduler.store import (
    ReminderDB,
    ScheduledMessageDB,
    init_scheduler_tables,
)
from plugins.stats.store import MessageStatsDB, init_stats_tables


class AsyncPluginDatabaseTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(
            database, "DB_PATH", os.path.join(self._tmpdir.name, "test_cache.db")
        )
        patcher.start()
        self.addCleanup(self._tmpdir.cleanup)
        self.addCleanup(patcher.stop)
        self.addAsyncCleanup(close_database)
        await init_database()


class PluginSchemaMigrationTest(AsyncPluginDatabaseTestCase):
    async def test_plugins_drop_indexes_left_by_old_versions(self) -> None:
        await init_scheduler_tables()
        await init_stats_tables()
        legacy = {
            "idx_message_stats_date": "message_stats (date)",
            "idx_reminders_fire_at": "reminders (fire_at, fired)",
        }
        async with db_connection() as conn:
            for name, target in legacy.items():
                await conn.execute(f"CREATE INDEX {name} ON {target}")
            await conn.execute("PRAGMA user_version = 0")

        await init_database()
        await init_scheduler_tables()
        await init_stats_tables()

        self.assertEqual(await get_schema_version(), SCHEMA_VERSION)
        async with (
            db_connection() as conn,
            conn.execute("SELECT name FROM sqlite_master WHERE type='index'") as cursor,
        ):
            indexes = {row["name"] for row in await cursor.fetchall()}
        self.assertFalse(indexes & legacy.keys())
        self.assertIn("idx_reminders_fired_fire_at", indexes)


class ScheduledMessageFlowTest(AsyncPluginDatabaseTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await init_scheduler_tables()

    async def test_crud_round_trip(self) -> None:
        task_id = await ScheduledMessageDB.create(
            "晨间问候", 8, 0, "channel-1", "area-1", "早上好", "0,1,2,3,4,5,6"
        )
        self.assertGreater(task_id, 0)
        tasks = await ScheduledMessageDB.get_all()
        self.assertEqual([t["id"] for t in tasks], [task_id])

        self.assertTrue(await ScheduledMessageDB.update(task_id, message_text="早安"))
        task = await ScheduledMessageDB.get_by_id(task_id)
        assert task is not None
        self.assertEqual(task["message_text"], "早安")

        self.assertIs(await ScheduledMessageDB.toggle(task_id), False)
        self.assertIs(await ScheduledMessageDB.toggle(task_id), True)
        self.assertTrue(await ScheduledMessageDB.delete(task_id))
        self.assertEqual(await ScheduledMessageDB.get_all(), [])

    async def test_due_task_is_returned_once_per_day(self) -> None:
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-01-01 08:00:00"):
            task_id = await ScheduledMessageDB.create("整点播报", 8, 0, "channel-1", "area-1", "整点了")
        due = await ScheduledMessageDB.get_due_tasks(9, 0, 0, "2026-01-01")
        self.assertEqual([t["id"] for t in due], [task_id])

        await ScheduledMessageDB.mark_fired(task_id, "2026-01-01")
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(9, 0, 0, "2026-01-01"), [])
        self.assertEqual(
            [t["id"] for t in await ScheduledMessageDB.get_due_tasks(9, 0, 1, "2026-01-02")],
            [task_id],
        )

    async def test_evening_creation_waits_until_next_morning(self) -> None:
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-01-01 20:00:00"):
            task_id = await ScheduledMessageDB.create("早安", 8, 0, "c", "A", "早上好")
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(20, 1, 3, "2026-01-01"), [])
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(7, 59, 4, "2026-01-02"), [])
        due = await ScheduledMessageDB.get_due_tasks(10, 15, 4, "2026-01-02")
        self.assertEqual([task["id"] for task in due], [task_id])

    async def test_chat_manages_only_tasks_owned_by_current_area(self) -> None:
        from plugins.scheduler.commands import SchedulerCommands

        local = await ScheduledMessageDB.create("本域早报", 8, 0, "a1", "A", "早上好")
        other = await ScheduledMessageDB.create("隔壁晚报", 20, 0, "b1", "B", "晚上好")
        host = mock.Mock()
        host.services.routing.access.is_admin.return_value = True
        host.sender.send_message = mock.AsyncMock()
        commands = SchedulerCommands(host, mock.Mock())
        await commands.run("schedule", "list", "", "a2", "A", "admin-a")
        listing = host.sender.send_message.await_args_list[-1].args[0]
        self.assertIn("本域早报", listing)
        self.assertNotIn("隔壁晚报", listing)
        for action in ("off", "on", "del"):
            await commands.run("schedule", action, str(other), "a2", "A", "admin-a")
            self.assertIn("未找到", host.sender.send_message.await_args_list[-1].args[0])
        self.assertEqual([(r["id"], r["enabled"]) for r in await ScheduledMessageDB.get_all(in_area="B")], [(other, 1)])
        for action, enabled in (("off", 0), ("on", 1)):
            await commands.run("schedule", action, str(local), "a2", "A", "admin-a")
            self.assertEqual((await ScheduledMessageDB.get_all(in_area="A"))[0]["enabled"], enabled)
        await commands.run("schedule", "del", str(local), "a2", "A", "admin-a")
        self.assertEqual([r["id"] for r in await ScheduledMessageDB.get_all()], [other])

    async def test_scheduler_validates_effective_target_and_skips_incomplete_rows(self) -> None:
        from plugins.scheduler import admin
        from plugins.scheduler.service import ScheduledMessageService

        with mock.patch("plugins.scheduler.store.cn_now", return_value="2020-01-01 00:00:00"):
            task_id = await ScheduledMessageDB.create("早报", 0, 0, "c", "A", "早上好")
        for fields in ({"area_id": " "}, {"channel_id": None}, {"weekdays": "1,7"}):
            with mock.patch.object(admin, "read_json_body", return_value=fields):
                response = await admin.admin_scheduled_messages_update(task_id, mock.Mock())
                self.assertEqual(response.status_code, 400)
        task = (await ScheduledMessageDB.get_all())[0]
        self.assertEqual((task["channel_id"], task["area_id"]), ("c", "A"))
        async with db_connection() as conn:
            await conn.execute("UPDATE scheduled_messages SET channel_id=' '")
        with self.assertRaises(ValueError):
            await ScheduledMessageDB.update(task_id, area_id="B")
        sender = mock.AsyncMock()
        await ScheduledMessageService(sender)._tick()
        sender.send_message.assert_not_awaited()
        self.assertEqual((await ScheduledMessageDB.get_all())[0]["last_fired_date"], "")
        await ScheduledMessageDB.update(task_id, channel_id=" c2 ")
        self.assertEqual((await ScheduledMessageDB.get_all())[0]["channel_id"], "c2")

    async def test_schedule_weekdays_match_chat_and_existing_rows(self) -> None:
        from plugins.scheduler.commands import SchedulerCommands

        host = mock.Mock()
        host.sender.send_message = mock.AsyncMock()
        commands = SchedulerCommands(host, mock.Mock())
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2020-01-01 00:00:00"):
            await commands.add_scheduled("08:00 [0, 1, 2, 1] 早上好", "c", "A")
            await commands.add_scheduled("08:00 [0,7] 错误星期", "c", "A")
        tasks = await ScheduledMessageDB.get_all()
        self.assertEqual([(t["weekdays"], t["message_text"]) for t in tasks], [("0,1,2", "早上好")])
        async with db_connection() as conn:
            await conn.execute("UPDATE scheduled_messages SET weekdays='0, 1, 2'")
        due = await ScheduledMessageDB.get_due_tasks(9, 0, 1, "2026-01-06")
        self.assertEqual([t["id"] for t in due], [tasks[0]["id"]])

    async def test_weekday_filter_excludes_other_days(self) -> None:
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2025-12-31 20:00:00"):
            await ScheduledMessageDB.create("周一提醒", 8, 0, "channel-1", "area-1", "周一了", "0")
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(9, 0, 3, "2026-01-01"), [])

    async def test_scheduler_service_tick_marks_task_fired(self) -> None:
        from plugins.scheduler.service import ScheduledMessageService

        with mock.patch("plugins.scheduler.store.cn_now", return_value="2020-01-01 00:00:00"):
            task_id = await ScheduledMessageDB.create("整点播报", 0, 0, "channel-1", "area-1", "整点了")
        sender = mock.AsyncMock()
        service = ScheduledMessageService(sender)
        with mock.patch("infrastructure.config.area_config.AreaConfigRegistry.is_plugin_enabled", return_value=False):
            await service._tick()
        sender.send_message.assert_not_awaited()
        self.assertEqual((await ScheduledMessageDB.get_all())[0]["last_fired_date"], "")
        await service._tick()
        sender.send_message.assert_awaited_once()
        task = await ScheduledMessageDB.get_by_id(task_id)
        assert task is not None
        self.assertEqual(task["last_fired_date"], database.cn_today())

    async def test_rechecks_latest_task_and_reminder_before_sending(self) -> None:
        from datetime import datetime

        from plugins.scheduler.service import ReminderService, ScheduledMessageService

        fixed_now = datetime(2026, 3, 10, 9, 0, 0, tzinfo=database.CN_TZ)
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-09 20:00:00"):
            t1 = await ScheduledMessageDB.create("第一条", 8, 0, "c1", "A", "msg-1")
            t2 = await ScheduledMessageDB.create("被停用", 8, 0, "c1", "A", "msg-disabled")
            t3 = await ScheduledMessageDB.create("被删除", 8, 0, "c1", "A", "msg-deleted")
            t4 = await ScheduledMessageDB.create("改到晚上", 8, 0, "c1", "A", "msg-rescheduled")
            t5 = await ScheduledMessageDB.create("改内容", 8, 0, "c1", "A", "old-content")

        sent: list[tuple[str, str]] = []

        async def _send_scheduled(text: str, *, channel: str, area: str) -> None:
            sent.append((channel, text))
            if text == "msg-1":
                await ScheduledMessageDB.toggle(t2)
                await ScheduledMessageDB.delete(t3)
                await ScheduledMessageDB.update(t4, cron_hour=21, cron_minute=0)
                await ScheduledMessageDB.update(t5, channel_id="c2", message_text="new-content")

        sender = mock.Mock(send_message=mock.AsyncMock(side_effect=_send_scheduled))
        service = ScheduledMessageService(sender)

        class _FixedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed_now

        with mock.patch("plugins.scheduler.service.datetime", _FixedDatetime):
            await service._tick()

        self.assertEqual(sent, [("c1", "msg-1"), ("c2", "new-content")])
        task4 = await ScheduledMessageDB.get_by_id(t4)
        assert task4 is not None
        self.assertEqual(task4["last_fired_date"], "")
        task1 = await ScheduledMessageDB.get_by_id(t1)
        assert task1 is not None
        self.assertEqual(task1["last_fired_date"], "2026-03-10")

        # 个人提醒在前一条发送等待时被删除，不应再发出
        r1 = await ReminderDB.create("u1", "c1", "A", "提醒1", "2026-03-10 08:50:00")
        r2 = await ReminderDB.create("u2", "c1", "A", "提醒2", "2026-03-10 08:51:00")
        sent_reminders: list[str] = []

        async def _send_reminder(text: str, **kwargs) -> None:
            sent_reminders.append(text)
            if "提醒1" in text:
                await ReminderDB.delete_user_reminder(r2, "u2")

        rem_sender = mock.Mock(send_message=mock.AsyncMock(side_effect=_send_reminder))
        with mock.patch("plugins.scheduler.service.cn_now", return_value="2026-03-10 09:00:00"):
            await ReminderService(rem_sender)._tick()

        self.assertEqual(len(sent_reminders), 1)
        self.assertIn("提醒1", sent_reminders[0])
        self.assertIsNotNone(await ReminderDB.get_by_id(r1))

    async def test_midnight_rollover_catches_up_2359_without_blocking_next_day(self) -> None:
        from datetime import datetime

        from plugins.scheduler.service import ScheduledMessageService

        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-10 10:00:00"):
            task_id = await ScheduledMessageDB.create("晚安", 23, 59, "c1", "A", "晚安啦")

        current_time = [datetime(2026, 3, 10, 23, 58, 30, tzinfo=database.CN_TZ)]

        class _ClockDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return current_time[0]

        fail_once = [True]
        sent_dates: list[str] = []

        async def _send(text: str, **kwargs) -> None:
            if fail_once[0]:
                fail_once[0] = False
                raise ConnectionError("brief outage")
            sent_dates.append(current_time[0].strftime("%Y-%m-%d %H:%M:%S"))

        sender = mock.Mock(send_message=mock.AsyncMock(side_effect=_send))
        service = ScheduledMessageService(sender, interval=120)

        with mock.patch("plugins.scheduler.service.datetime", _ClockDatetime):
            # 23:58:30 尚未到期
            await service._tick()
            self.assertEqual(sent_dates, [])

            # 跨午夜到 00:00:30 遇到短暂断网 -> 失败后保留重试机会
            current_time[0] = datetime(2026, 3, 11, 0, 0, 30, tzinfo=database.CN_TZ)
            await service._tick()
            self.assertEqual(sent_dates, [])

            # 00:02:30 网络恢复 -> 补发 3/10 的 23:59 任务，并记为 2026-03-10
            current_time[0] = datetime(2026, 3, 11, 0, 2, 30, tzinfo=database.CN_TZ)
            await service._tick()
            self.assertEqual(sent_dates, ["2026-03-11 00:02:30"])
            task = await ScheduledMessageDB.get_by_id(task_id)
            assert task is not None
            self.assertEqual(task["last_fired_date"], "2026-03-10")

            # 当天 23:59 照常再次触发，不受昨天补发影响
            current_time[0] = datetime(2026, 3, 11, 23, 59, 10, tzinfo=database.CN_TZ)
            await service._tick()
            self.assertEqual(len(sent_dates), 2)
            task_next = await ScheduledMessageDB.get_by_id(task_id)
            assert task_next is not None
            self.assertEqual(task_next["last_fired_date"], "2026-03-11")

    async def test_reenabling_morning_task_in_afternoon_does_not_backfill_today(self) -> None:
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-09 07:00:00"):
            task_id = await ScheduledMessageDB.create("早报", 8, 0, "c1", "A", "早上好")
            self.assertIs(await ScheduledMessageDB.toggle(task_id), False)

        # 次日下午 15:00 重新启用，不应在当天下午立刻补发早报
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-10 15:00:00"):
            self.assertIs(await ScheduledMessageDB.toggle(task_id), True)
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(15, 5, 1, "2026-03-10"), [])
        # 再下一个早上 08:00 正常触发
        due_next = await ScheduledMessageDB.get_due_tasks(8, 0, 2, "2026-03-11")
        self.assertEqual([t["id"] for t in due_next], [task_id])

        # 通过 update(enabled=1) 重新启用同样遵守启用时间下限
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-11 07:00:00"):
            self.assertTrue(await ScheduledMessageDB.update(task_id, enabled=0))
        with mock.patch("plugins.scheduler.store.cn_now", return_value="2026-03-11 16:00:00"):
            self.assertTrue(await ScheduledMessageDB.update(task_id, enabled=1))
        self.assertEqual(await ScheduledMessageDB.get_due_tasks(16, 5, 2, "2026-03-11"), [])


class PushDeliveryTest(AsyncPluginDatabaseTestCase):
    async def test_steam_retries_only_failed_subscriptions(self) -> None:
        from plugins.steam_price import SteamPricePlugin
        from plugins.steam_price.monitor import SteamPriceMonitor
        from plugins.steam_price.store import SteamPriceStore

        store = SteamPriceStore()
        await store.setup()
        handler = mock.Mock()
        handler.sender.send_message = mock.AsyncMock()
        plugin = SteamPricePlugin()
        plugin._store = store
        await plugin._toggle_channel_push(True, "admin", handler, "offers", "A")
        reply = handler.sender.send_message.await_args
        assert reply is not None
        self.assertIn("目前没有已关注的游戏", reply.args[0])
        for area in ("A", "B", "C"):
            await store.add_personal_watch(area, "game", 1, "游戏", 1, 1, "personal", area)
            await store.subscribe_channel("offers", area)
        api = mock.AsyncMock()
        api.itad_price_overview.return_value = {"game": {"current_price": 1, "current_cut": 80}}
        api.itad_history_low.return_value = {"game": {"price": 1}}
        monitor = SteamPriceMonitor({}, api, store)
        monitor._handler = handler
        delivered = []

        async def send(_text, *, channel, area, **_kwargs):
            if area == "B" and offline:
                raise ConnectionError("频道暂不可用")
            delivered.append((area, channel))

        handler.sender.send_message.side_effect = send
        offline = True
        with mock.patch(
            "infrastructure.config.area_config.AreaConfigRegistry.is_plugin_enabled",
            side_effect=lambda area, name: area != "C",
        ):
            await monitor._tick()
            self.assertCountEqual(delivered, [("A", "personal"), ("A", "offers")])
            offline = False
            await monitor._tick()
            await monitor._tick()
        self.assertCountEqual(delivered, [(a, c) for a in ("A", "B") for c in ("personal", "offers")])
        await monitor._tick()
        self.assertCountEqual(delivered, [(a, c) for a in ("A", "B", "C") for c in ("personal", "offers")])

    async def test_steam_keeps_zero_history_low(self) -> None:
        from plugins.steam_price.monitor import SteamPriceMonitor
        from plugins.steam_price.store import SteamPriceStore

        store = SteamPriceStore()
        await store.setup()
        await store.add_personal_watch("u", "game", 1, "游戏", 10, 5, "c", "A")
        monitor = SteamPriceMonitor({}, mock.AsyncMock(), store)
        await monitor._check_personal_alerts(
            await store.get_all_personal_watches(),
            {"game": {"current_price": 8, "lowest_price": 5}},
            {"game": {"price": 0.0}},
        )
        self.assertEqual((await store.get_all_personal_watches())[0]["lowest_price"], 0.0)

    async def test_steam_realerts_after_price_recovery_mentions_user_and_uses_live_min_discount(
        self,
    ) -> None:
        from infrastructure.config.constants import build_mention
        from plugins.steam_price.monitor import SteamPriceMonitor
        from plugins.steam_price.store import SteamPriceStore

        store = SteamPriceStore()
        await store.setup()
        await store.add_personal_watch("user-42", "game", 100, "返场测试", 20.0, 4.0, "personal", "A")
        # 模拟旧配置 min_discount=50 时开启的频道订阅。
        await store.subscribe_channel("offers", "A", min_discount=50)

        handler = mock.Mock()
        sent_calls: list[tuple[str, str, str, dict]] = []

        async def record_send(text, *, channel, area, **kwargs):
            sent_calls.append((text, channel, area, kwargs))

        handler.sender.send_message = mock.AsyncMock(side_effect=record_send)
        api = mock.AsyncMock()
        api.itad_history_low.return_value = {"game": {"price": 4.0, "currency": "CNY", "cut": 80}}

        # 第一场 4 元（-80%）促销：个人与频道各发一次，同场复轮不重复发。
        api.itad_price_overview.return_value = {
            "game": {"current_price": 4.0, "current_cut": 80, "current_currency": "CNY"}
        }
        monitor = SteamPriceMonitor({"min_discount_for_push": 50}, api, store)
        monitor._handler = handler
        await monitor._tick()
        await monitor._tick()
        self.assertEqual([(c, a) for _, c, a, _ in sent_calls], [("personal", "A"), ("offers", "A")])
        personal_text, _, _, personal_kwargs = sent_calls[0]
        self.assertIn(build_mention("user-42"), personal_text)
        self.assertEqual(personal_kwargs["mentionList"][0]["person"], "user-42")
        self.assertIn("CNY 4.00", personal_text)

        # 恢复原价 20 元（0%）：退出触发区间并清除去重记录。
        api.itad_price_overview.return_value = {
            "game": {"current_price": 20.0, "current_cut": 0, "current_currency": "CNY"}
        }
        await monitor._tick()
        self.assertEqual(len(sent_calls), 2)

        # 下一场同价 4 元返场：个人与频道均应再次通知。
        api.itad_price_overview.return_value = {
            "game": {"current_price": 4.0, "current_cut": 80, "current_currency": "CNY"}
        }
        await monitor._tick()
        self.assertEqual(len(sent_calls), 4)

        # 响应缺少该游戏（例如接口失败）时保留去重状态，恢复同价时不重复发。
        api.itad_price_overview.return_value = {}
        await monitor._tick()
        api.itad_price_overview.return_value = {
            "game": {"current_price": 4.0, "current_cut": 80, "current_currency": "CNY"}
        }
        await monitor._tick()
        self.assertEqual(len(sent_calls), 4)

        # 成功返回但明确无当前报价（current: null）时清除去重，再次出现同价报价应重新通知。
        api.itad_price_overview.return_value = {
            "game": {"current_price": None, "current_cut": 0, "current_currency": ""}
        }
        await monitor._tick()
        api.itad_price_overview.return_value = {
            "game": {"current_price": 4.0, "current_cut": 80, "current_currency": "CNY"}
        }
        await monitor._tick()
        self.assertEqual(len(sent_calls), 6)

        # 再恢复原价后，把全局最低折扣从 50 调低到 30，旧订阅也应收到 40% 特惠推送。
        api.itad_price_overview.return_value = {
            "game": {"current_price": 20.0, "current_cut": 0, "current_currency": "CNY"}
        }
        await monitor._tick()
        api.itad_price_overview.return_value = {
            "game": {"current_price": 12.0, "current_cut": 40, "current_currency": "CNY"}
        }
        reloaded_monitor = SteamPriceMonitor({"min_discount_for_push": 30}, api, store)
        reloaded_monitor._handler = handler
        await reloaded_monitor._tick()
        self.assertEqual(sent_calls[-1][1:3], ("offers", "A"))
        self.assertIn("-40%", sent_calls[-1][0])

    async def test_steam_skips_alerts_unsubscribed_while_fetching_prices(self) -> None:
        from plugins.steam_price.monitor import SteamPriceMonitor
        from plugins.steam_price.store import SteamPriceStore

        store = SteamPriceStore()
        await store.setup()
        watch_id = await store.add_personal_watch("user-1", "game", 100, "退订测试", 20.0, 4.0, "personal", "A")
        await store.subscribe_channel("offers", "A", min_discount=50)

        handler = mock.Mock()
        handler.sender.send_message = mock.AsyncMock()
        api = mock.AsyncMock()

        async def slow_overview(_ids):
            await store.remove_personal_watch(watch_id, "user-1")
            await store.unsubscribe_channel("offers", "A")
            return {"game": {"current_price": 4.0, "current_cut": 80, "current_currency": "CNY"}}

        api.itad_price_overview.side_effect = slow_overview
        api.itad_history_low.return_value = {"game": {"price": 4.0, "currency": "CNY"}}

        monitor = SteamPriceMonitor({"min_discount_for_push": 50}, api, store)
        monitor._handler = handler
        await monitor._tick()
        handler.sender.send_message.assert_not_awaited()

    async def test_steam_preserves_history_currency_without_current_and_supports_list_alias(
        self,
    ) -> None:
        from plugins.steam_price import SteamPricePlugin, _format_game_detail
        from plugins.steam_price.api import SteamPriceApiClient
        from plugins.steam_price.store import SteamPriceStore

        api = SteamPriceApiClient({"api_key": "k", "country": "CN"})
        responses = {
            "/games/overview/v2": {
                "prices": [{
                    "id": "gid-cn",
                    "current": None,
                    "lowest": {
                        "price": {"amount": 52.0, "currency": "CNY"},
                        "cut": 50,
                        "shop": {"name": "Steam"},
                        "timestamp": "2026-10-01T00:00:00Z",
                    },
                }],
            },
            "/games/historylow/v1": [{
                "id": "gid-cn",
                "low": {
                    "price": {"amount": 48.0, "currency": "CNY"},
                    "cut": 60,
                    "shop": {"name": "Steam"},
                    "timestamp": "2026-09-01T00:00:00Z",
                },
            }],
        }

        async def fake_post(url, **_kwargs):
            for suffix, payload in responses.items():
                if url.endswith(suffix):
                    return payload
            return {}

        with (
            mock.patch.object(api, "_resolve_game", mock.AsyncMock(return_value={
                "itad_id": "gid-cn",
                "title": "国区游戏",
                "appid": 12345,
            })),
            mock.patch.object(api, "_post_json", side_effect=fake_post),
        ):
            detail = await api.search_and_price("国区游戏")

        assert detail is not None
        rendered = _format_game_detail(detail)
        self.assertIn("史低: CNY 48.00", rendered)
        self.assertIn("近期低价: CNY 52.00", rendered)
        self.assertNotIn("USD 48.00", rendered)

        store = SteamPriceStore()
        await store.setup()
        await store.add_personal_watch("u-list", "gid-cn", 12345, "国区游戏", 60.0, 48.0, "c", "A")
        plugin = SteamPricePlugin()
        plugin._config = {"enabled": True}
        plugin._store = store
        plugin._api = mock.Mock(configured=True)
        handler = mock.Mock()
        handler.sender.send_message = mock.AsyncMock()
        await plugin.dispatch_command("list", "c", "A", "u-list", handler)
        reply = handler.sender.send_message.await_args
        assert reply is not None
        self.assertIn("我的 Steam 关注列表", reply.args[0])
        self.assertIn("国区游戏", reply.args[0])

    async def test_delta_existing_subscriptions_keep_snapshot_on_upgrade(self) -> None:
        from plugins.delta_force.store import DeltaForceStore

        async with db_connection() as conn:
            await conn.executescript(
                """
                CREATE TABLE delta_force_place_push (
                    user_id TEXT, channel_id TEXT, area_id TEXT, last_snapshot TEXT, updated_at TEXT,
                    PRIMARY KEY (user_id, channel_id, area_id)
                );
                INSERT INTO delta_force_place_push VALUES ('user','c','A','[{"key":"item"}]','2026-01-01');
                """
            )
        store = DeltaForceStore()
        await store.setup()
        await store.setup()
        row = (await store.list_place_push_subscriptions())[0]
        self.assertEqual(row["last_snapshot"], [{"key": "item"}])
        self.assertEqual(row["pending_messages"], [])

    async def test_delta_retry_survives_restart_and_account_switch_resets_observations(self) -> None:
        from plugins.delta_force.place_push import DeltaForcePlacePushManager
        from plugins.delta_force.store import DeltaForceStore

        store = DeltaForceStore()
        await store.setup()
        await store.set_active_token("user", "first")
        active = {"data": {"places": [
            {"placeName": "工作台", "level": 1, "objectDetail": {"name": "工具"}, "leftTime": 60}
        ]}}
        empty = {"data": {"places": []}}
        tasks = DeltaForcePlacePushManager.extract_active_tasks(active)
        await store.upsert_place_push_subscription("user", "c", "A", tasks, token="first")
        api = mock.AsyncMock()
        api.get_place_status.return_value = empty
        handler = mock.Mock()
        handler.sender.send_message = mock.AsyncMock(side_effect=ConnectionError())
        worker = DeltaForcePlacePushManager({}, api, store)
        worker._handler = handler
        await worker._tick()
        await store.set_active_token("user", "first")
        api.get_place_status.return_value = active
        handler.sender.send_message = mock.AsyncMock()
        worker = DeltaForcePlacePushManager({}, api, DeltaForceStore())
        worker._handler = handler
        await worker._tick()
        await worker._tick()
        handler.sender.send_message.assert_awaited_once()

        async def switch_during_request(token):
            await store.set_active_token("user", "second")
            return empty

        api.get_place_status.side_effect = switch_during_request
        await worker._tick()
        api.get_place_status.side_effect = None
        api.get_place_status.return_value = empty
        await worker._tick()
        handler.sender.send_message.assert_awaited_once()
        api.get_place_status.assert_awaited_with("second")
        self.assertFalse(await worker.subscribe("user", "c", "A", tasks, token="first"))
        row = (await store.list_place_push_subscriptions())[0]
        self.assertEqual((row["last_snapshot"], row["pending_messages"]), ([], []))

    async def test_delta_push_preserves_disabled_and_failed_targets(self) -> None:
        from plugins.delta_force.daily_push import DeltaForceDailyKeywordPushManager
        from plugins.delta_force.place_push import DeltaForcePlacePushManager
        from plugins.delta_force.store import DeltaForceStore

        store = DeltaForceStore()
        await store.setup()
        await store.set_active_token("user", "token")
        tasks = [{"key": key, "object_name": key, "left_time": 1} for key in ("物品一", "物品二")]
        for area in ("A", "B", "C"):
            await store.upsert_place_push_subscription("user", "place", area, tasks, token="token")
            await store.upsert_daily_keyword_push_subscription("daily", area)
        api = mock.AsyncMock()
        api.get_place_status.return_value = {"data": {"places": []}}
        api.get_daily_keyword.return_value = {"data": {"list": [{"secret": "1234"}]}}
        handler = mock.Mock()
        delivered = []

        async def send(text, *, channel, area):
            if area == "B" and offline:
                raise ConnectionError("暂不可用")
            if channel == "place":
                self.assertIn("物品一", text)
                self.assertIn("物品二", text)
            delivered.append((area, channel))

        handler.sender.send_message = mock.AsyncMock(side_effect=send)
        place = DeltaForcePlacePushManager({}, api, store)
        daily = DeltaForceDailyKeywordPushManager({"daily_keyword_push_time": "00:00"}, api, store)
        place._handler = daily._handler = handler
        offline = True
        with mock.patch(
            "infrastructure.config.area_config.AreaConfigRegistry.is_plugin_enabled",
            side_effect=lambda area, name: area != "C",
        ):
            await place._tick()
            await daily._tick()
            remaining = {s["area_id"]: s for s in await store.list_place_push_subscriptions()}
            self.assertEqual(remaining["A"]["pending_messages"], [])
            self.assertEqual(remaining["B"]["last_snapshot"], [])
            self.assertEqual(len(remaining["B"]["pending_messages"]), 2)
            self.assertEqual(remaining["C"]["last_snapshot"], tasks)
            offline = False
            await place._tick()
            await daily._tick()
        await place._tick()
        await daily._tick()
        self.assertCountEqual(delivered, [(a, c) for a in ("A", "B", "C") for c in ("daily", "place")])


class ReminderFlowTest(AsyncPluginDatabaseTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await init_scheduler_tables()

    async def test_pending_reminder_fires_once(self) -> None:
        reminder_id = await ReminderDB.create(
            "user-1", "channel-1", "area-1", "喝水", "2026-01-01 08:00:00"
        )
        pending = await ReminderDB.get_pending("2026-01-01 09:00:00")
        self.assertEqual([r["id"] for r in pending], [reminder_id])
        await ReminderDB.mark_fired(reminder_id)
        self.assertEqual(await ReminderDB.get_pending("2026-01-01 09:00:00"), [])

    async def test_future_reminder_is_not_pending(self) -> None:
        await ReminderDB.create("user-1", "c", "a", "开会", "2026-12-31 08:00:00")
        self.assertEqual(await ReminderDB.get_pending("2026-01-01 09:00:00"), [])

    async def test_user_scoped_queries(self) -> None:
        rid = await ReminderDB.create("user-1", "c", "a", "任务", "2026-12-31 08:00:00")
        await ReminderDB.create("user-2", "c", "a", "别人的任务", "2026-12-31 08:00:00")
        self.assertEqual(await ReminderDB.count_user_pending("user-1"), 1)
        self.assertEqual([r["id"] for r in await ReminderDB.get_user_pending("user-1")], [rid])
        self.assertFalse(await ReminderDB.delete_user_reminder(rid, "user-2"))
        self.assertTrue(await ReminderDB.delete_user_reminder(rid, "user-1"))
        self.assertEqual(await ReminderDB.count_user_pending("user-1"), 0)

    async def test_reminder_service_lifecycle_and_quota(self) -> None:
        from plugins.scheduler.service import ReminderService

        await ReminderDB.create("user-1", "channel-1", "area-1", "喝水", "2020-01-01 08:00:00")
        sender = mock.AsyncMock()
        await ReminderService(sender)._tick()
        sender.send_message.assert_awaited_once()
        self.assertEqual(await ReminderDB.get_all_pending(), [])

        service = ReminderService(mock.AsyncMock(), max_per_user=1)
        reply_ok = await service.create_reminder("30分钟后 第一件事", "channel-1", "area-1", "user-1")
        reply_full = await service.create_reminder("40分钟后 第二件事", "channel-1", "area-1", "user-1")
        self.assertIn("已设置提醒", reply_ok)
        self.assertIn("最多只能有", reply_full)
        self.assertEqual(await ReminderDB.count_user_pending("user-1"), 1)


class MessageStatsTest(AsyncPluginDatabaseTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await init_stats_tables()

    async def asyncTearDown(self) -> None:
        await MessageStatsDB.stop(timeout=1.0)

    async def test_increment_is_buffered_until_flush(self) -> None:
        today = cn_today()
        await MessageStatsDB.increment(today, "channel-1", "area-1", "user-1")
        self.assertEqual(await MessageStatsDB.get_today_total(), 0)
        await MessageStatsDB.flush()
        self.assertEqual(await MessageStatsDB.get_today_total(), 1)

    async def test_repeated_increments_accumulate(self) -> None:
        today = cn_today()
        for _ in range(3):
            await MessageStatsDB.increment(today, "channel-1", "area-1", "user-1")
        await MessageStatsDB.increment(today, "channel-1", "area-1", "user-2")
        await MessageStatsDB.flush()
        self.assertEqual(await MessageStatsDB.get_today_total("area-1"), 4)
        self.assertEqual(await MessageStatsDB.get_active_users_today("area-1"), 2)
        ranking = await MessageStatsDB.get_user_ranking("area-1", days=7, limit=10)
        self.assertEqual([(r["user_id"], r["total"]) for r in ranking], [("user-1", 3), ("user-2", 1)])

    async def test_stop_flushes_buffered_rows(self) -> None:
        await MessageStatsDB.increment(cn_today(), "channel-1", "area-1", "user-1")
        await MessageStatsDB.stop(timeout=1.0)
        self.assertEqual(await MessageStatsDB.get_today_total(), 1)

    async def test_window_excludes_eighth_day_and_daily_series_fills_zero_days(self) -> None:
        from datetime import datetime

        from infrastructure.storage.database import CN_TZ

        fixed_now = datetime(2026, 12, 7, 12, 0, tzinfo=CN_TZ)
        # 11-30 为第 8 天，不应计入近 7 天；11-23 为第 15 天，不应计入近 14 天。
        for _ in range(5):
            await MessageStatsDB.increment("2026-11-30", "channel-1", "area-1", "user-old")
        await MessageStatsDB.increment("2026-11-23", "channel-1", "area-1", "user-older")
        await MessageStatsDB.increment("2026-11-27", "channel-1", "area-1", "user-mid")
        await MessageStatsDB.increment("2026-12-01", "channel-1", "area-1", "user-a")
        await MessageStatsDB.increment("2026-12-07", "channel-1", "area-1", "user-a")
        await MessageStatsDB.increment("2026-12-07", "channel-1", "area-1", "user-b")
        await MessageStatsDB.flush()

        with mock.patch("plugins.stats.store.datetime") as mock_dt:
            mock_dt.now.return_value = fixed_now

            ranking = await MessageStatsDB.get_user_ranking("area-1", days=7, limit=10)
            self.assertEqual(
                [(r["user_id"], r["total"]) for r in ranking],
                [("user-a", 2), ("user-b", 1)],
            )
            self.assertEqual(await MessageStatsDB.get_user_total("area-1", "user-old", days=7), 0)
            self.assertEqual(await MessageStatsDB.get_week_total("area-1"), 3)

            channel_daily = await MessageStatsDB.get_channel_daily("channel-1", "area-1", days=7)
            self.assertEqual(
                [(row["date"], row["total"]) for row in channel_daily],
                [("2026-12-01", 1), ("2026-12-07", 2)],
            )

            all_daily = await MessageStatsDB.get_all_daily(days=14)
            self.assertEqual(len(all_daily), 14)
            self.assertEqual(all_daily[0]["date"], "2026-11-24")
            self.assertEqual(all_daily[-1]["date"], "2026-12-07")
            by_date = {row["date"]: row["total"] for row in all_daily}
            self.assertEqual(by_date["2026-11-27"], 1)
            self.assertEqual(by_date["2026-11-28"], 0)
            self.assertEqual(by_date["2026-11-30"], 5)
            self.assertEqual(by_date["2026-12-02"], 0)
            self.assertEqual(by_date["2026-12-07"], 2)

    async def test_channel_ranking_ensures_user_names_before_rendering(self) -> None:
        from plugins.stats import _ranking_text

        today = cn_today()
        await MessageStatsDB.increment(today, "channel-1", "area-1", "uid-10001")
        await MessageStatsDB.increment(today, "channel-1", "area-1", "uid-10001")
        await MessageStatsDB.increment(today, "channel-1", "area-1", "uid-10002")
        await MessageStatsDB.flush()

        names: dict[str, str] = {}

        async def fake_ensure_users(uids):
            for uid in uids:
                names[uid] = f"昵称-{uid[-1]}"
            return dict(names)

        resolver = mock.Mock()
        resolver.ensure_users = mock.AsyncMock(side_effect=fake_ensure_users)
        resolver.user = mock.Mock(side_effect=lambda uid: names.get(uid, uid[:6]))

        with mock.patch("plugins.stats.get_resolver", return_value=resolver):
            text = await _ranking_text("channel-1", "area-1")

        resolver.ensure_users.assert_awaited_once_with(["uid-10001", "uid-10002"])
        self.assertIn("昵称-1", text)
        self.assertIn("昵称-2", text)


class MessageStatsLifecycleTest(unittest.IsolatedAsyncioTestCase):
    async def test_final_flush_does_not_exceed_remaining_stop_budget(self) -> None:
        from plugins.stats.store import _MessageStatsBatcher

        batcher = _MessageStatsBatcher()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def blocking_flush() -> None:
            entered.set()
            await asyncio.wait_for(release.wait(), timeout=1)

        with mock.patch.object(batcher, "flush", side_effect=blocking_flush):
            await batcher.increment("2026-08-02", "channel", "area", "user")
            loop = asyncio.get_running_loop()
            started_at = loop.time()
            await batcher.stop(timeout=0.03)
            elapsed = loop.time() - started_at

            self.assertTrue(entered.is_set(), "关停必须真的触发最终刷入")
            self.assertLess(elapsed, 0.5, "刷入超预算时不得无限期阻塞关停")
            release.set()

    async def test_stop_cancels_the_flush_task_when_over_budget(self) -> None:
        """超预算的刷入任务必须被取消，不能留下悬挂任务拖住事件循环。"""
        from plugins.stats.store import _MessageStatsBatcher

        batcher = _MessageStatsBatcher()
        release = asyncio.Event()

        async def blocking_flush() -> None:
            await asyncio.wait_for(release.wait(), timeout=2)

        with mock.patch.object(batcher, "flush", side_effect=blocking_flush):
            await batcher.increment("2026-08-02", "channel", "area", "user")
            task = batcher._task
            self.assertIsNotNone(task)

            await batcher.stop(timeout=0.02)

            assert task is not None
            self.assertTrue(task.done())
            self.assertIsNone(batcher._task, "停过之后不应残留任务引用")
            release.set()

    async def test_stop_without_running_task_still_flushes(self) -> None:
        from plugins.stats.store import _MessageStatsBatcher

        batcher = _MessageStatsBatcher()
        flush = mock.AsyncMock()

        with mock.patch.object(batcher, "flush", flush):
            await batcher.stop(timeout=1)

        flush.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
