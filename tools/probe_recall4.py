"""实测：给 文件传输助手 发一条消息 → 右键气泡 → 观测是否出现菜单（mmui::XMenu*），并 dump 证据。

用法：$env:PYTHONPATH="src"; python tools\probe_recall4.py [chat]
"""
from __future__ import annotations

import json
import sys
import time

from wechat_auto import win32
from wechat_auto.config import Config
from wechat_auto.logutil import setup
from wechat_auto.ui import controls as C
from wechat_auto.ui.client import WeChatUI
from wechat_auto.ui.recall import Recaller

CHAT = sys.argv[1] if len(sys.argv) > 1 else "文件传输助手"


def dump_menu_classes(ui: WeChatUI) -> list[str]:
    seen: dict[str, int] = {}
    for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=9000):
        cls = C.ctrl_class(ctrl) or ""
        if cls.startswith("mmui::XMenu") or "Menu" in cls:
            seen[cls] = seen.get(cls, 0) + 1
    return [f"{k} x{v}" for k, v in seen.items()]


def main() -> int:
    setup("INFO")
    cfg = Config.load()
    cfg.allow.chats = [CHAT]
    ui = WeChatUI(cfg)
    ui.attach()
    ui.ensure_ready()
    ui.ensure_chat(CHAT)
    print("chat ok:", ui.current_chat_name())

    stamp = time.strftime("%H:%M:%S")
    res = ui.send_text(CHAT, f"【撤回测试】{stamp}")
    print("send:", res.ok, res.method, res.payload)
    time.sleep(0.8)

    items = ui.read_items()
    print("items:", len(items))
    for m in items[-4:]:
        print("  -", m.kind, repr((m.text or "")[:30]), m.rect, "dir", m.direction)

    r = Recaller(ui, cfg)
    target = r._pick(items, None, None)
    print("target:", target.kind, repr((target.text or "")[:30]), target.rect)

    before = {w["hwnd"] for w in win32.top_windows()}
    for point in r._right_click_candidates(target.rect):
        r._escape()
        time.sleep(0.2)
        win32.set_foreground(ui.hwnd)
        time.sleep(0.25)
        with ui.keep_focus():
            ok = win32.bg_click(ui.hwnd, *point, button="right")
        print("right-click", point, "->", ok)
        found = r._wait_menu(1200)
        after = [w for w in win32.top_windows() if w["hwnd"] not in before]
        print("  menu items:", len(found), [C.ctrl_name(x) for x in found][:8])
        print("  new windows:", [(hex(w["hwnd"]), w["cls"], w["rect"]) for w in after])
        print("  menu classes in tree:", dump_menu_classes(ui))
        if found:
            break
    print(json.dumps({"ok": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
