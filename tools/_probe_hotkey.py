"""探测：微信全局热键 Ctrl+Alt+W 是否能像用户一样把窗口从托盘唤出并重建 UIA 树。

只在 hwnd 处于托盘隐藏态时按热键（先看当前状态决定按几次）。
用法：
    $env:PYTHONPATH='src'; python tools/_probe_hotkey.py
"""

from __future__ import annotations

import ctypes
import sys
import time

from wechat_auto import win32
from wechat_auto.config import Config
from wechat_auto.ui.client import WeChatUI
from wechat_auto.ui import controls as C
from wechat_auto import selectors as S

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_W = 0x57
KEYEVENTF_KEYUP = 0x0002


def tap_hotkey() -> None:
    u32 = win32.user32
    u32.keybd_event(VK_CONTROL, 0, 0, 0)
    u32.keybd_event(VK_MENU, 0, 0, 0)
    u32.keybd_event(VK_W, 0, 0, 0)
    time.sleep(0.05)
    u32.keybd_event(VK_W, 0, KEYEVENTF_KEYUP, 0)
    u32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def main() -> int:
    cfg = Config.load("config.example.toml")
    ui = WeChatUI(cfg)
    ui.attach(force=True)
    h = ui.hwnd

    def tree() -> bool:
        ui.attach(force=True)
        return C.find_aid(ui.main, S.SESSION_LIST_AID) is not None

    def state(tag: str) -> None:
        print(
            f"{tag} vis={win32.is_visible(h)} fg={win32.foreground_hwnd()} "
            f"tree={tree()} rect={win32.window_rect(h)}",
            flush=True,
        )

    prev = win32.foreground_hwnd()
    state("start")
    was_visible = win32.is_visible(h)

    # 隐藏态：按一次热键应是「打开微信」；可见态：先不动，避免把用户眼前的窗口关掉。
    if not was_visible:
        tap_hotkey()
        for i in range(6):
            time.sleep(0.5)
            state(f"hotkey+{0.5 * (i + 1):.1f}s")
            if tree():
                break
    else:
        print("窗口可见（可能是上次探针留下的），不按热键隐藏它。", flush=True)

    # 收尾：如果热键把微信带到前台，还给原来的前台窗口。
    if win32.foreground_hwnd() == h and prev and prev != h:
        print("restore_foreground:", win32.restore_foreground(prev), flush=True)
    ui.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())