"""真机验证：微信不在前台时，搜索框兜底是否也不抢前台。

微信在前台时直接跳过（不改动用户屏幕上的窗口）。
"""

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
    fg0 = win32.foreground_hwnd()
    print("hwnd", ui.hwnd, "fg0", fg0)
    if fg0 == ui.hwnd:
        print("SKIP: 微信正在前台，不在用户眼前做实验")
        return 2

    ui.show_window()   # park 到屏幕外
    print("parked rect", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())
    try:
        ok = ui.set_search("文件传输助手")
        time.sleep(0.6)
        rows = [s.name for s in ui.list_sessions()]
        fg1 = win32.foreground_hwnd()
        matches = [(s.name, s.rect) for s in ui._match_sessions("文件传输助手")]
        ui.clear_search()
        time.sleep(0.4)
        fg2 = win32.foreground_hwnd()
        print("set_search", ok, "rows", len(rows), rows[:4])
        print("match", matches)
        print("fg1", fg1, "fg2", fg2, "wx_took_fg", ui.hwnd in (fg1, fg2))
        guard = getattr(ui, "_frida", None)
        print("guard blocked", guard.blocked() if guard else None)
        # 判据：微信有没有把前台抢过去；fg0 可能是 0（锁屏/无前台），不能直接比较
        return 0 if ui.hwnd not in (fg1, fg2) else 1
    finally:
        ui.release()
        print("release rect", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())


if __name__ == "__main__":
    raise SystemExit(main())
