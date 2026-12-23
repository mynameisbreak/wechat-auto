"""诊断：UIA SetFocus 到会话列表后投递键盘（Home/PgDn/方向键）能否翻动列表。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402

VK_HOME = 0x24
VK_END = 0x23
VK_PAGEDOWN = 0x22
VK_PAGEUP = 0x21
VK_DOWN = 0x28


def key(hwnd: int, vk: int) -> None:
    win32.send_message(hwnd, win32.WM_KEYDOWN, vk, 0)
    win32.send_message(hwnd, win32.WM_KEYUP, vk, 0)
    time.sleep(0.15)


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
        lst = ui.session_list_ctrl()
        print("list", bool(lst), "rect", win32.window_rect(ui.hwnd))
        try:
            lst.SetFocus()
        except Exception as exc:  # noqa: BLE001
            print("SetFocus err", exc)
        time.sleep(0.3)
        print("fg after SetFocus", win32.foreground_hwnd())
        print("t0", len(ui.list_sessions()), [s.name for s in ui.list_sessions()][:4])
        print("chat0", repr(ui.current_chat()))

        key(ui.hwnd, VK_END)
        print("after END", [s.name for s in ui.list_sessions()][:5], "chat", repr(ui.current_chat()))
        key(ui.hwnd, VK_HOME)
        print("after HOME", [s.name for s in ui.list_sessions()][:5], "chat", repr(ui.current_chat()))
        for _ in range(3):
            key(ui.hwnd, VK_PAGEDOWN)
        print("after PGDNx3", len(ui.list_sessions()), [s.name for s in ui.list_sessions()][:6],
              "chat", repr(ui.current_chat()))
        print("fg", win32.foreground_hwnd())
        guard = getattr(ui, "_frida", None)
        print("guard", guard.blocked() if guard else None)
        return 0
    finally:
        ui.release()
        print("released", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())


if __name__ == "__main__":
    raise SystemExit(main())