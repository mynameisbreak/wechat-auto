"""诊断：SetValue 后回车 / UIA SetFocus 后 WM_CHAR 是否能触发微信搜索。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402

VK_RETURN = 0x0D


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
    try:
        edit = ui.search_edit()
        # A: SetValue + 回车
        ui.set_search("文件传输助手")
        time.sleep(0.5)
        win32.send_message(ui.hwnd, win32.WM_KEYDOWN, VK_RETURN, 0)
        win32.send_message(ui.hwnd, win32.WM_KEYUP, VK_RETURN, 0)
        time.sleep(0.8)
        print("A rows", len(ui.list_sessions()), [s.name for s in ui.list_sessions()][:6])
        print("A value", repr(edit.GetValuePattern().Value if edit.GetValuePattern() else None))
        ui.clear_search()
        time.sleep(0.4)

        # B: UIA SetFocus 后 WM_CHAR
        try:
            edit.SetFocus()
        except Exception as exc:  # noqa: BLE001
            print("SetFocus err", exc)
        time.sleep(0.4)
        print("fg after SetFocus", win32.foreground_hwnd())
        for ch in "文件传输助手":
            win32.send_message(ui.hwnd, win32.WM_CHAR, ord(ch), 0)
            time.sleep(0.06)
        time.sleep(0.9)
        print("B value", repr(edit.GetValuePattern().Value if edit.GetValuePattern() else None))
        print("B rows", len(ui.list_sessions()), [s.name for s in ui.list_sessions()][:6])
        print("fg after B", win32.foreground_hwnd())
        guard = getattr(ui, "_frida", None)
        print("guard", guard.blocked() if guard else None)
        return 0
    finally:
        ui.release()
        print("released", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())


if __name__ == "__main__":
    raise SystemExit(main())