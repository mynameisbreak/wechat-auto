"""真机：在微信不在前台时撤回一条指定的自己消息，打印 fg 轨迹。"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402
from wechat_auto.ui.recall import Recaller  # noqa: E402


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
text = sys.argv[2] if len(sys.argv) > 2 else None

cfg = Config.load(ROOT / "config.example.toml")
ui = WeChatUI(cfg, logger=Log())
ui.attach()
before = win32.foreground_hwnd()
if before == ui.hwnd:
    print("SKIP: 微信正在前台，不在用户眼前做实验")
    ui._stop_guard()
    raise SystemExit(2)

guard_before = None if ui._frida is None else ui._frida.blocked()
err = ""
res = None
try:
    res = Recaller(ui, cfg, Log()).recall(chat, text=text, force=False)
except Exception as exc:  # noqa: BLE001
    err = f"{type(exc).__name__}: {exc}"

after = win32.foreground_hwnd()
guard_after = None if ui._frida is None else ui._frida.blocked()
rect_now = win32.window_rect(ui.hwnd)
ui._stop_guard()
ui.release()

payload = {
    "chat": chat,
    "text": text,
    "error": err,
    "ok": None if res is None else res.ok,
    "method": None if res is None else res.method,
    "detail": None if res is None else res.detail,
    "steps": None if res is None else res.steps,
    "fg_before": before,
    "fg_after": after,
    "wx_took_fg": ui.hwnd in (before, after),
    "guard_before": guard_before,
    "guard_after": guard_after,
    "rect_before_release": rect_now,
    "rect_after_release": win32.window_rect(ui.hwnd),
    "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
}
out = ROOT / "logs" / "e2e_recall_last.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(payload, ensure_ascii=False, indent=2))
code = 0 if (res is not None and res.ok and ui.hwnd not in (before, after)) else 1
sys.stdout.flush()
os._exit(code)   # frida 会话线程可能残留，硬退出避免脚本挂住
