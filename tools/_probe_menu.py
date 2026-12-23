"""诊断：对指定消息的每个右键候选点，打印弹出的菜单项，定位「撤回」在哪。"""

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
from wechat_auto.ui import controls as C  # noqa: E402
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
text = sys.argv[2] if len(sys.argv) > 2 else "闭环验证 173548"

cfg = Config.load(ROOT / "config.example.toml")
ui = WeChatUI(cfg, logger=Log())
ui.attach()
before = win32.foreground_hwnd()
if before == ui.hwnd:
    print("SKIP: 微信正在前台")
    ui._stop_guard()
    raise SystemExit(2)

out = {"chat": chat, "text": text, "fg_before": before, "probes": []}
try:
    with ui.keep_focus():
        ui.ensure_ready()
        ui.ensure_chat(chat)
        items = ui.read_items()
        rec = Recaller(ui, cfg, Log())
        target = rec._pick(items, text, None)
        out["target"] = {"kind": target.kind, "text": target.text, "rect": target.rect,
                         "direction": target.direction}
        pts = rec._right_click_candidates(target.rect)
        left, top, right, bottom = target.rect
        if target.kind == 'file' and right - left > 210:
            pts.insert(0, (right - 210, (top + bottom) // 2))
        out["points"] = pts
        for pt in pts:
            if ui.current_chat() != chat:
                break
            win32.bg_click(ui.hwnd, *pt, button='right')
            menu = rec._wait_menu(900)
            names = list(dict.fromkeys(C.ctrl_name(c).strip() for c in menu if C.ctrl_name(c).strip()))
            wins = rec._menu_windows()
            out["probes"].append({
                "point": pt,
                "names": names,
                "menu_windows": [(w["hwnd"], w["cls"], w["rect"]) for w in wins],
                "menu_items": [(C.ctrl_name(c).strip(), C.ctrl_rect(c)) for c in menu],
            })
            # 关闭菜单
            for w in wins:
                rec._escape(w["hwnd"])
            if not C.wait_for(lambda: not rec._menu_items(), timeout_ms=600):
                rec._escape()
                C.wait_for(lambda: not rec._menu_items(), timeout_ms=300)
            time.sleep(0.2)
            if any(n == '撤回' for n in names):
                break
finally:
    out["fg_after"] = win32.foreground_hwnd()
    out["guard"] = None if ui._frida is None else ui._frida.blocked()[-6:]
    ui._stop_guard()
    ui.release()
    out["rect_after"] = win32.window_rect(ui.hwnd)
    (ROOT / "logs" / "probe_menu_last.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.stdout.flush()
    os._exit(0)
