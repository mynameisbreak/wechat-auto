"""真机验证：会话搜索框兜底（不抢前台、不依赖滚轮）。"""

from __future__ import annotations

import time
from pathlib import Path

from wechat_auto import win32
from wechat_auto.config import Config
from wechat_auto.ui.client import WeChatUI


def main() -> int:
    cfg = Config.load(Path("config.example.toml"))
    ui = WeChatUI(cfg)
    ui.attach()
    print("hwnd", ui.hwnd, "fg after attach", win32.foreground_hwnd())
    print("rect", win32.window_rect(ui.hwnd), "vis", win32.is_visible(ui.hwnd))

    print("search_edit", ui.search_edit() is not None, "fg", win32.foreground_hwnd())
    print("set_search", ui.set_search("文件传输助手"), "fg", win32.foreground_hwnd())
    time.sleep(0.6)
    print("fg after settle", win32.foreground_hwnd())
    names = [s.name for s in ui.list_sessions()]
    print("filtered rows", len(names), names[:6])
    matches = ui._match_sessions("文件传输助手")
    print("match", [(s.name, s.rect) for s in matches])

    ui.clear_search()
    time.sleep(0.4)
    print("after clear", len(ui.list_sessions()), [s.name for s in ui.list_sessions()][:6])
    print("fg after", win32.foreground_hwnd())
    guard = getattr(ui, "_frida", None)
    print("guard", guard, "blocked", guard.blocked() if guard else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
