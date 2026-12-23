"""真机只读端到端：park → 读 UIA → release，全程前台不变。

不做任何点击/键入，只用 sessions 列会话，用来验证
`no_activate + offscreen + frida_guard` 组合在真实微信上不抢前台。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.cli import main  # noqa: E402


def main_() -> int:
    cfg_path = ROOT / "config.example.toml"
    fg_before = win32.foreground_hwnd()
    code = main(["-c", str(cfg_path), "sessions"])
    fg_after = win32.foreground_hwnd()
    print(
        json.dumps(
            {
                "fg_before": fg_before,
                "fg_after": fg_after,
                "foreground_unchanged": fg_before == fg_after,
                "exit": code,
            },
            ensure_ascii=False,
        )
    )
    return 0 if code == 0 and fg_before == fg_after else 1


if __name__ == "__main__":
    raise SystemExit(main_())
