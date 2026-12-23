"""Can UIA read the chat while the WeChat window stays hidden?

    set PYTHONPATH=src
    <py313> tools/uia_hidden_probe.py 328558

Prints the window state, then walks the control tree looking for the message
list, without showing or activating anything.
"""
import sys

import uiautomation as auto

HWND = int(sys.argv[1]) if len(sys.argv) > 1 else 328558


def walk(ctrl, depth=0, limit_depth=6):
    if depth > limit_depth:
        return
    try:
        children = ctrl.GetChildren()
    except Exception as exc:  # noqa: BLE001
        print("  " * depth, "children failed:", exc)
        return
    for child in children:
        try:
            cls = child.ClassName
            name = (child.Name or "")[:40]
            r = child.BoundingRectangle
            print(
                "  " * depth
                + f"{child.ControlTypeName:<28} cls={cls[:34]:<34} name={name!r} "
                f"rect=({r.left},{r.top},{r.right},{r.bottom})"
            )
        except Exception as exc:  # noqa: BLE001
            print("  " * depth, "node failed:", exc)
            continue
        walk(child, depth + 1, limit_depth)


def main() -> int:
    win = auto.ControlFromHandle(HWND)
    print("control:", win, "name:", win.Name, "class:", win.ClassName)
    print("offscreen:", win.IsOffscreen, "enabled:", win.IsEnabled)
    walk(win, 0, 4)
    return 0


if __name__ == "__main__":
    sys.exit(main())
