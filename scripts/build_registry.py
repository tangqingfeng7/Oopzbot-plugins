#!/usr/bin/env python3
"""打包云端插件并生成 registry.json 索引。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS_ROOT = REPO_ROOT / "plugins"
DEFAULT_DIST_DIR = REPO_ROOT / "dist"
DEFAULT_BASE_URL = "https://github.com/tangqingfeng7/Oopzbot-plugins/releases/latest/download"

_EXCLUDED_DIR_NAMES = frozenset(
    {
        "__pycache__",
        "node_modules",
        "admin_ui",
        "client",
        ".git",
        ".pytest_cache",
        ".ruff_cache",
    }
)
_EXCLUDED_SUFFIXES = (".pyc", ".pyo", ".tsbuildinfo")
_EXCLUDED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db", ".install_meta.json"})


def _resolve_bot_src(bot_repo: str | None) -> Path | None:
    candidates: list[Path] = []
    if bot_repo:
        p = Path(bot_repo).resolve()
        candidates.extend([p / "src", p])
    env_src = os.environ.get("OOPZBOT_SRC", "").strip()
    if env_src:
        candidates.append(Path(env_src).resolve())
    sibling = REPO_ROOT.parent / "bot" / "src"
    candidates.append(sibling)
    for item in candidates:
        if (item / "domain" / "plugins" / "base.py").is_file():
            return item
    return None


def _export_plugin_schema_if_possible(
    plugin_id: str,
    bot_src: Path | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """借助主程序 SDK 实例化插件，导出最新 schema.json 与 example.json。"""
    if bot_src is None:
        return None, None
    src_str = str(bot_src)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    from infrastructure.runtime.plugin_runtime.config_assets import (
        build_plugin_config_example,
        build_plugin_config_schema,
    )
    from infrastructure.runtime.plugin_runtime.module_tools import build_plugin_instance

    instance = build_plugin_instance(
        plugin_id,
        plugins_dir=PLUGINS_ROOT,
        project_root=str(bot_src.parent),
    )
    return build_plugin_config_schema(instance), build_plugin_config_example(instance)


def _iter_runtime_files(plugin_dir: Path) -> list[Path]:
    files: list[Path] = []
    for root, dirs, filenames in os.walk(plugin_dir):
        dirs[:] = sorted(d for d in dirs if d not in _EXCLUDED_DIR_NAMES)
        for filename in sorted(filenames):
            if filename in _EXCLUDED_FILE_NAMES or filename.endswith(_EXCLUDED_SUFFIXES):
                continue
            files.append(Path(root) / filename)
    return files


def _validate_plugin_dir(plugin_dir: Path, manifest: dict[str, Any]) -> None:
    plugin_id = plugin_dir.name
    if manifest.get("id") != plugin_id:
        raise ValueError(f"{plugin_id}/plugin.json 的 id ({manifest.get('id')}) 与目录名不一致")
    if not str(manifest.get("version") or "").strip():
        raise ValueError(f"{plugin_id}/plugin.json 缺少 version")
    if not (plugin_dir / "__init__.py").is_file():
        raise ValueError(f"{plugin_id} 缺少入口 __init__.py")

    if manifest.get("has_admin_ui"):
        entry_rel = str(manifest.get("admin_ui_entry") or "assets/admin/index.mjs")
        ui_bundle = plugin_dir / entry_rel
        if not ui_bundle.is_file() or ui_bundle.stat().st_size == 0:
            raise FileNotFoundError(
                f"{plugin_id} 声明了 has_admin_ui=true，但未找到已编译产物 {entry_rel}（请先运行 admin-ui 构建）"
            )

    if (plugin_dir / "client" / "package.json").is_file():
        client_bundle = plugin_dir / "assets" / "app.js"
        if not client_bundle.is_file() or client_bundle.stat().st_size == 0:
            raise FileNotFoundError(
                f"{plugin_id} 包含 client/ 前端源码，但未找到编译产物 assets/app.js"
            )


def _pack_plugin(
    plugin_dir: Path,
    manifest: dict[str, Any],
    dist_dir: Path,
    *,
    schema_data: dict[str, Any] | None,
    example_data: dict[str, Any] | None,
) -> tuple[Path, str, int]:
    plugin_id = plugin_dir.name
    version = str(manifest["version"]).strip()
    archive_name = f"{plugin_id}-{version}.zip"
    archive_path = dist_dir / archive_name

    # 使用固定时间戳保证同源码打包出的 zip 哈希稳定可复现
    fixed_dt = (2026, 1, 1, 0, 0, 0)
    runtime_files = _iter_runtime_files(plugin_dir)
    written_rel: set[str] = set()

    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file_path in runtime_files:
            rel = file_path.relative_to(plugin_dir).as_posix()
            written_rel.add(rel)
            zinfo = zipfile.ZipInfo(f"{plugin_id}/{rel}", date_time=fixed_dt)
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = 0o644 << 16
            zf.writestr(zinfo, file_path.read_bytes())

        if schema_data is not None and "schema.json" not in written_rel:
            zinfo = zipfile.ZipInfo(f"{plugin_id}/schema.json", date_time=fixed_dt)
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = 0o644 << 16
            zf.writestr(zinfo, (json.dumps(schema_data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

        if example_data is not None and "example.json" not in written_rel:
            zinfo = zipfile.ZipInfo(f"{plugin_id}/example.json", date_time=fixed_dt)
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = 0o644 << 16
            zf.writestr(zinfo, (json.dumps(example_data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    raw = archive_path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    return archive_path, sha256, len(raw)


def build_all(
    *,
    dist_dir: Path,
    base_url: str,
    bot_repo: str | None = None,
) -> dict[str, Any]:
    dist_dir.mkdir(parents=True, exist_ok=True)
    bot_src = _resolve_bot_src(bot_repo)
    clean_base = base_url.rstrip("/")

    entries: list[dict[str, Any]] = []
    for plugin_dir in sorted(p for p in PLUGINS_ROOT.iterdir() if p.is_dir()):
        manifest_path = plugin_dir / "plugin.json"
        if not manifest_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        _validate_plugin_dir(plugin_dir, manifest)

        schema_data, example_data = _export_plugin_schema_if_possible(plugin_dir.name, bot_src)
        archive_path, sha256, size = _pack_plugin(
            plugin_dir,
            manifest,
            dist_dir,
            schema_data=schema_data,
            example_data=example_data,
        )

        entry = {
            "id": manifest["id"],
            "name": manifest.get("name") or manifest["id"],
            "version": manifest["version"],
            "description": manifest.get("description", ""),
            "author": manifest.get("author", ""),
            "min_bot_version": manifest.get("min_bot_version", "1.0.0"),
            "ui_api_version": manifest.get("ui_api_version"),
            "python_dependencies": manifest.get("python_dependencies", []),
            "tags": manifest.get("tags", []),
            "commands": manifest.get("commands", []),
            "has_admin_ui": bool(manifest.get("has_admin_ui", False)),
            "homepage": manifest.get(
                "homepage",
                f"https://github.com/tangqingfeng7/Oopzbot-plugins/tree/main/plugins/{manifest['id']}",
            ),
            "changelog": manifest.get("changelog", ""),
            "download_url": f"{clean_base}/{archive_path.name}",
            "sha256": sha256,
            "size": size,
        }
        entries.append(entry)
        print(f"[pack] {entry['id']} v{entry['version']} -> {archive_path.name} ({size} B, sha256={sha256[:12]}...)")

    registry = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plugins": entries,
    }
    registry_path = dist_dir / "registry.json"
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[done] Generated {registry_path} with {len(entries)} plugins.")
    return registry


def main() -> int:
    parser = argparse.ArgumentParser(description="打包 Oopzbot 云端插件并生成 registry.json")
    parser.add_argument("--dist", default=str(DEFAULT_DIST_DIR), help="输出目录（默认 dist/）")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="zip 下载基础 URL 前缀")
    parser.add_argument("--bot-repo", default="", help="Oopzbot 主仓库路径（用于自动导出 schema.json）")
    args = parser.parse_args()
    build_all(
        dist_dir=Path(args.dist),
        base_url=args.base_url,
        bot_repo=args.bot_repo or None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
