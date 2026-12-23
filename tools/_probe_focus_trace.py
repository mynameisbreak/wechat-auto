"""诊断：UIA SetFocus 会话列表是否会把微信激活到前台，以及 restore 能否还原。

微信在前台时跳过（不打扰）。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402


def main() -> int:
    cfg = Config.load(ROOT / "config.example.toml")
    ui = WeChatUI(cfg)
    ui.attach()
    fg0 = win32.foreground_hwnd()
    print("fg0", fg0, "hwnd", ui.hwnd)
    if fg0 == ui.hwnd:
        print("SKIP: 微信在前台")
        return 2
    ui.show_window()
    print("after park fg", win32.foreground_hwnd())
    try:
        lst = ui.session_list_ctrl()
        prev = win32.foreground_hwnd()
        t0 = time.time()
        lst.SetFocus()
        print("after SetFocus fg", win32.foreground_hwnd(), "ms", int((time.time() - t0) * 1000))
        win32.send_message(ui.hwnd, win32.WM_KEYDOWN, win32.VK_HOME, 0)
        win32.send_message(ui.hwnd, win32.WM_KEYUP, win32.VK_HOME, 0)
        print("after HOME fg", win32.foreground_hwnd())
        if win32.foreground_hwnd() == ui.hwnd and prev != ui.hwnd:
            ok = win32.restore_foreground(prev)
            print("restore ->", ok, "fg", win32.foreground_hwnd())
        # 也试一下 ui._key_sessions 自带的还原
        prev2 = win32.foreground_hwnd()
        ui._key_sessions(win32.VK_HOME)
        print("after _key_sessions fg", win32.foreground_hwnd(), "prev2", prev2)
        guard = getattr(ui, "_frida", None)
        print("guard", guard.blocked() if guard else None)
        return 0
    finally:
        ui.release()
        print("released fg", win32.foreground_hwnd(), "rect", win32.window_rect(ui.hwnd))


if __name__ == "__main__":
    raise SystemExit(main())