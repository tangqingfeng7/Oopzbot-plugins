import importlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import ensure_test_paths

ensure_test_paths()

from fastapi import APIRouter
from fastapi.testclient import TestClient

import interfaces.web.web_player as web_player
import interfaces.web.web_rate_limit as web_rate_limit
from interfaces.web.plugin_routes import register_web
from interfaces.web.runtime import WebRuntimeState


class PluginAdminRoutesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.runtime = WebRuntimeState()
        self.runtime.bind(music=SimpleNamespace(), plugins=SimpleNamespace(), plugin_host=SimpleNamespace())
        self.addAsyncCleanup(self.runtime.close)
        web_rate_limit.reset_all()
        self.app = web_player.create_web_app(self.runtime)
        router = APIRouter()
        for name in ("screen_share.web", "screen_share.admin", "stats.admin", "scheduler.admin"):
            router.include_router(importlib.import_module(f"plugins.{name}").router)
        router.include_router(importlib.import_module("plugins.keyword_reply.admin").build_router(dict))
        self.addCleanup(register_web(self.app, router))
        self.client = TestClient(self.app, client=("127.0.0.1", 50000))

    def test_screen_share_heartbeat_rate_limit_is_per_presenter(self) -> None:
        service = SimpleNamespace(heartbeat=AsyncMock(return_value={"ok": True}))
        with patch("plugins.screen_share.web.get_screen_share_service", return_value=service):
            for _ in range(30):
                response = self.client.post(
                    "/screen-share/api/presenter/heartbeat",
                    headers={"Cookie": "oopz_screen_presenter=presenter-a"},
                )
                self.assertEqual(response.status_code, 200)
            blocked = self.client.post(
                "/screen-share/api/presenter/heartbeat",
                headers={"Cookie": "oopz_screen_presenter=presenter-a"},
            )
            other_presenter = self.client.post(
                "/screen-share/api/presenter/heartbeat",
                headers={"Cookie": "oopz_screen_presenter=presenter-b"},
            )
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(other_presenter.status_code, 200)

    def test_screen_share_stop_api_requires_admin_login_and_stops_when_authed(self) -> None:
        session_id = "session-abcdefghijkl"
        with patch.object(web_player.cfg, "admin_enabled", return_value=True):
            denied = self.client.post(f"/admin/api/screen-shares/{session_id}/stop", json={})
        self.assertEqual(denied.status_code, 401)

        session = {"id": session_id, "status": "active", "area": "a1", "channel": "c1", "presenter_uid": "u1"}
        service = SimpleNamespace(stop_by_id=AsyncMock(return_value=session))
        announce = AsyncMock()
        with (
            patch.object(web_player.cfg, "admin_enabled", return_value=True),
            patch.object(web_player, "is_admin_authorized", return_value=True),
            patch("plugins.screen_share.admin.get_screen_share_service", return_value=service),
            patch("plugins.screen_share.admin.announce_ended", announce),
        ):
            response = self.client.post(f"/admin/api/screen-shares/{session_id}/stop", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["session_id"], session_id)
        service.stop_by_id.assert_awaited_once_with(session_id, reason="admin_stop")
        announce.assert_awaited_once_with(session)

    def test_plugin_admin_html_shells_and_scheduler_templates(self) -> None:
        with (
            patch.object(web_player.cfg, "admin_enabled", return_value=True),
            patch.object(web_player, "is_admin_authorized", return_value=True),
        ):
            for path in ("/admin/screen-share", "/admin/activity", "/admin/scheduler", "/admin/keyword-reply"):
                res = self.client.get(path)
                self.assertEqual(res.status_code, 200)
                self.assertIn('id="admin-root"', res.text)
            tpl_res = self.client.get("/admin/api/scheduled-message-templates")
            self.assertEqual(tpl_res.status_code, 200)
            self.assertTrue(len(tpl_res.json()["items"]) >= 1)

        with (
            patch.object(web_player.cfg, "admin_enabled", return_value=True),
            patch.object(web_player, "is_admin_authorized", return_value=True),
            patch("plugins.scheduler.admin.ScheduledMessageDB.create", return_value=99) as create_task,
        ):
            apply_res = self.client.post(
                "/admin/api/scheduled-message-templates/morning/apply",
                json={"channel_id": "channel-1", "area_id": "area-1"},
            )
        self.assertEqual(apply_res.status_code, 200)
        self.assertEqual(apply_res.json()["id"], 99)
        create_task.assert_called_once()


if __name__ == "__main__":
    unittest.main()
