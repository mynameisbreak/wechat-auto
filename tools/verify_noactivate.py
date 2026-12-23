"""真机验证 no_activate 三个新 win32 封装：可见性、最小化、前台窗口、矩形是否前后一致。

用法：python tools/verify_noactivate.py [hwnd] [--keep]
默认 hwnd=328558（微信主窗口）。不加 --keep 时结束时恢复为隐藏（原状）。
"""

from __future__ import annotations

import sys
import time

from wechat_auto import win32 as w


def snap(tag: str, hwnd: int) -> dict:
    d = {
        "visible": w.is_visible(hwnd),
        "minimized": w.is_minimized(hwnd),
        "fg": w.foreground_hwnd(),
        "rect": w.window_rect(hwnd),
    }
    print(f"{tag}: {d}")
    return d


def main() -> int:
    hwnd = 328558
    keep = "--keep" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        hwnd = int(args[0])

    before = snap("before", hwnd)
    if not w.is_window(hwnd):
        print("窗口不存在")
        return 1

    ok = w.show_no_activate(hwnd)
    time.sleep(0.8)
    after_show = snap(f"after show_no_activate({ok})", hwnd)

    ok2 = w.send_to_bottom(hwnd)
    time.sleep(0.4)
    after_bottom = snap(f"after send_to_bottom({ok2})", hwnd)

    verdict = {
        "became_visible": (not before["visible"]) and after_show["visible"],
        "fg_unchanged": after_show["fg"] == before["fg"] and after_bottom["fg"] == before["fg"],
        "rect_unchanged": after_bottom["rect"] == before["rect"],
        "unminimized": (not after_show["minimized"]),
    }
    print("verdict:", verdict)

    if not keep:
        w.hide_window(hwnd)
        time.sleep(0.3)
        snap("restored(hidden)", hwnd)
    return 0 if all(verdict.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
