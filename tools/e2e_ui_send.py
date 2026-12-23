"""真机：直接用 WeChatUI 发送一条文字，打印 fg 轨迹与 frida guard 的拦截日志。"""

from __future__ import annotations

import json
import sys
import time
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


chat = sys.argv[1] if len(sys.argv) > 1 else "文件传输助手"
text = sys.argv[2] if len(sys.argv) > 2 else f"后台发送验证 {time.strftime('%H%M%S')}"

cfg = Config.load(ROOT / "config.example.toml")
ui = WeChatUI(cfg, logger=Log())
ui.attach()
before = win32.foreground_hwnd()
guard_before = None if ui._frida is None else ui._frida.blocked()

err = ""
try:
    ui.send_text(chat, text, verify=True)
except Exception as exc:  # noqa: BLE001
    err = f"{type(exc).__name__}: {exc}"

after = win32.foreground_hwnd()
guard_after = None if ui._frida is None else ui._frida.blocked()
ui._stop_guard()
ui.release()

print(json.dumps({
    "chat": chat,
    "text": text,
    "error": err,
    "fg_before": before,
    "fg_after": after,
    "foreground_unchanged": before == after,
    "guard_before": guard_before,
    "guard_after": guard_after,
    "rect_after_release": win32.window_rect(ui.hwnd) if ui.hwnd else None,
}, ensure_ascii=False, indent=2))
