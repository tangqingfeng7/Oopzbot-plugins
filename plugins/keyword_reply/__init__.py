"""普通聊天消息的关键词自动回复插件。"""

from collections.abc import Callable, Mapping
from typing import Any

from domain.plugins.base import BotModule, PluginMetadata
from domain.plugins.plugin_config import (
    PluginConfig,
    PluginConfigField,
    PluginConfigSpec,
    PluginConfigValidationError,
)
from infrastructure.config.logger import get_logger
from interfaces.web.plugin_routes import AdminNavItem

from . import admin

logger = get_logger("KeywordReply")

DEFAULT_REPLIES = {
    "你好": "你好呀！我是 Oopz Bot ~",  # noqa: RUF001
    "帮助": "输入 /help 查看可用命令",
    "ping": "pong!",
}


def parse_replies(value: Any, *, allow_duplicates: bool = False) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise PluginConfigValidationError("keyword_replies 必须是 {关键词: 回复} 对象")
    parsed: dict[str, str] = {}
    seen: dict[str, str] = {}
    for raw_key, raw_val in value.items():
        keyword = str(raw_key).strip()
        reply = str(raw_val)
        if not keyword or not reply.strip():
            continue
        normalized = keyword.lower()
        existing = seen.get(normalized)
        if existing is not None:
            if allow_duplicates:
                logger.warning(
                    "关键词配置存在重复项（忽略大小写），保留 %r 并忽略 %r",
                    existing,
                    keyword,
                )
                continue
            raise PluginConfigValidationError(
                f"关键词重复（忽略大小写）: {existing!r} 与 {keyword!r}"
            )
        seen[normalized] = keyword
        parsed[keyword] = reply
    return parsed


def _parse_loaded_replies(value: Any) -> dict[str, str]:
    """启动加载已有配置时保留首条有效规则，避免旧配置文件导致插件无法启动。"""
    return parse_replies(value, allow_duplicates=True)


def match_reply(replies: Mapping[str, str], content: str) -> str | None:
    """先找与整条消息相同的关键词，再按较长关键词优先做包含匹配（均不区分大小写）。"""
    text = content.strip().lower()
    if not text:
        return None
    normalized = [
        (keyword.strip().lower(), reply)
        for keyword, reply in replies.items()
        if keyword.strip()
    ]
    for key, reply in normalized:
        if key == text:
            return reply
    for key, reply in sorted(normalized, key=lambda item: (-len(item[0]), item[0])):
        if key in text:
            return reply
    return None


class KeywordReplyPlugin(BotModule):
    def __init__(self):
        self._replies: dict[str, str] = dict(DEFAULT_REPLIES)
        self._unregister_web: Callable[[], None] | None = None

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata("keyword_reply", "普通聊天消息的关键词自动回复")

    @property
    def config_spec(self) -> PluginConfigSpec:
        return PluginConfigSpec((
            PluginConfigField(
                "keyword_replies",
                required=True,
                default=DEFAULT_REPLIES,
                cast=_parse_loaded_replies,
                description="关键词 → 回复内容；先整句匹配，再按包含匹配（较长关键词优先），不区分大小写",
            ),
        ))

    def validate_config_update(self, config: PluginConfig) -> PluginConfig:
        validated = self.config_spec.apply(config)
        if "keyword_replies" in config:
            parse_replies(config["keyword_replies"], allow_duplicates=False)
        return validated

    @property
    def private_modules(self) -> tuple[str, ...]:
        return (f"{__name__}.admin",)

    @property
    def replies(self) -> dict[str, str]:
        return dict(self._replies)

    async def handle_message(self, text, channel, area, user, handler) -> bool:
        reply = match_reply(self._replies, text)
        if not reply:
            return False
        await handler.sender.send_message(reply, channel=channel, area=area)
        return True

    async def on_load(self, handler, config=None) -> None:
        self._replies = parse_replies(
            (config or {}).get("keyword_replies", DEFAULT_REPLIES),
            allow_duplicates=True,
        )
        if self._unregister_web is None:
            self._unregister_web = handler.register_web(
                admin.build_router(lambda: self.replies),
                admin_nav=AdminNavItem(
                    "keyword-reply",
                    "/admin/keyword-reply",
                    "关键词",
                    ui_module="/admin/api/plugins/keyword_reply/ui/index.mjs",
                    ui_api_version=1,
                    plugin_name="keyword_reply",
                    plugin_version=self.metadata.version,
                ),
            )

    async def on_unload(self) -> None:
        if self._unregister_web is not None:
            self._unregister_web()
            self._unregister_web = None
