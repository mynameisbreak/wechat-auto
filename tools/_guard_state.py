"""检查 UI.attach() 之后 frida guard 是否真的起来了。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402


class Log:
    def debug(self, *a, **k):
        pass

    def info(self, *a, **k):
        print("INFO", *a)

    def warning(self, *a, **k):
        print("WARN", *a)

    def error(self, *a, **k):
        print("ERR", *a)


cfg = Config.load(ROOT / "config.example.toml")
ui = WeChatUI(cfg, logger=Log())
ui.attach()
print(json.dumps({
    "hwnd": ui.hwnd,
    "frida_guard_cfg": getattr(cfg.behavior, "frida_guard", "<missing>"),
    "guard": None if ui._frida is None else type(ui._frida).__name__,
}, ensure_ascii=False))
if ui._frida is not None:
    print("blocked:", json.dumps(ui._frida.blocked(), ensure_ascii=False))
ui._stop_guard()
print("after stop:", ui._frida)
