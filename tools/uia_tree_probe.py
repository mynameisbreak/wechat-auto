"""Measure when WeChat's MMUI accessibility tree appears.

Sequence: report foreground, try activation, probe tree, restore foreground.
"""
import ctypes
import ctypes.wintypes as w
import sys
import time

import uiautomation as auto

HWND = 328558
RESTORE = 395374  # DeepSeek Harness browser window


def count(ctrl, depth=0, limit=6):
    total = 0
    names = []
    try:
        children = ctrl.GetChildren()
    except Exception as exc:  # noqa: BLE001
        return 0, [f"err {exc}"]
    for child in children:
        total += 1
        try:
            names.append(f"{child.ControlTypeName}/{child.ClassName[:26]}/{(child.Name or '')[:16]}")
        except Exception:  # noqa: BLE001
            names.append("?")
        if depth < limit:
            sub, sub_names = count(child, depth + 1, limit)
            total += sub
            names.extend(sub_names)
    return total, names


def main() -> int:
    u = ctypes.windll.user32
    print("fg", u.GetForegroundWindow(), "vis", u.IsWindowVisible(HWND))
    win = auto.ControlFromHandle(HWND)
    n, names = count(win)
    print("passive tree nodes:", n, names[:6])

    print("activating...")
    auto.SetForegroundWindow(HWND)
    time.sleep(1.2)
    print("fg now", u.GetForegroundWindow())
    auto.SetFocus(HWND)
    time.sleep(1.2)
    n2, names2 = count(win)
    print("after activate nodes:", n2)
    print("sample:", names2[:12])

    print("restoring DSH")
    auto.SetForegroundWindow(RESTORE)
    time.sleep(0.6)
    print("fg after restore", u.GetForegroundWindow())
    return 0


if __name__ == "__main__":
    sys.exit(main())
