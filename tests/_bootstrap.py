"""测试公共路径引导：自动定位本插件仓库与主程序 src 目录。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PLUGINS_REPO_ROOT = Path(__file__).resolve().parents[1]


def ensure_test_paths() -> Path:
    repo_str = str(PLUGINS_REPO_ROOT)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)

    env_src = os.environ.get("OOPZBOT_SRC", "").strip()
    candidates = []
    if env_src:
        candidates.append(Path(env_src))
    candidates.extend([
        PLUGINS_REPO_ROOT.parent / "bot" / "src",
        PLUGINS_REPO_ROOT.parent / "Oopzbot" / "src",
        PLUGINS_REPO_ROOT.parent / "bot-core" / "src",
    ])
    for cand in candidates:
        if cand.is_dir():
            src_str = str(cand.resolve())
            if src_str not in sys.path:
                sys.path.insert(0, src_str)
            return cand.resolve()
    raise RuntimeError("未找到主程序 src 目录，请设置环境变量 OOPZBOT_SRC")
