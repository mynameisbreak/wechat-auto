"""Is UIA broken for everything, or only for the hidden WeChat window?"""
import ctypes
import time

import uiautomation as auto

TARGETS = {
    "dsh(395374)": 395374,
    "arke(2689866)": 2689866,
    "wechat(328558)": 328558,
    "tray(262334)": 262334,
}


def count(ctrl, depth=0, limit=3):
    total = 0
    try:
        children = ctrl.GetChildren()
    except Exception as exc:  # noqa: BLE001
        return 0
    for child in children:
        total += 1
        if depth < limit:
            total += count(child, depth + 1, limit)
    return total


def main() -> int:
    u = ctypes.windll.user32
    print("fg:", u.GetForegroundWindow())
    for label, hwnd in TARGETS.items():
        try:
            win = auto.ControlFromHandle(hwnd)
            n = count(win)
            print(f"{label:<18} nodes={n:<5} name={win.Name!r} class={win.ClassName}")
        except Exception as exc:  # noqa: BLE001
            print(f"{label:<18} ERROR {exc}")
    # try focusing WeChat then recount
    win = auto.ControlFromHandle(328558)
    try:
        win.SetFocus()
        print("SetFocus ok")
    except Exception as exc:  # noqa: BLE001
        print("SetFocus failed", exc)
    time.sleep(1.0)
    print("fg after focus:", u.GetForegroundWindow(), "wechat nodes:", count(win))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
