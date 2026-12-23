"""一次性 UIA 结构探针：只读，不改微信状态。

用法:
    py -3.13 tools\probe_tree.py [hwnd] [outfile]
默认 hwnd=自动找 mmui::MainWindow。
"""
from __future__ import annotations

import json
import sys
import time

import uiautomation as auto

MAX_DEPTH = int(sys.argv[3]) if len(sys.argv) > 3 else 12
MAX_NODES = int(sys.argv[4]) if len(sys.argv) > 4 else 12000

KEYS = (
    "session", "Session", "Message", "message", "Msg",
    "Chat", "chat", "Send", "send", "Input", "input",
    "Title", "title", "List", "list", "TextEdit", "Button",
    "撤回", "菜单", "Menu", "Popup", "popup",
)


def find_main_window():
    """优先按 hwnd，其次按类名扫描桌面顶层。"""
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        h = int(sys.argv[1])
        return auto.ControlFromHandle(h)
    root = auto.GetRootControl()
    for w in root.GetChildren():
        try:
            if w.ClassName == "mmui::MainWindow":
                return w
        except Exception:
            continue
    raise SystemExit("未找到 mmui::MainWindow，请手动传 hwnd")


def rect_of(ctrl):
    try:
        r = ctrl.BoundingRectangle
        return [int(r.left), int(r.top), int(r.right), int(r.bottom)]
    except Exception:
        return None


def walk(ctrl, depth, nodes, limit):
    if depth > limit or len(nodes) >= MAX_NODES:
        return
    try:
        children = ctrl.GetChildren()
    except Exception:
        return
    for c in children:
        if len(nodes) >= MAX_NODES:
            return
        rec = {"d": depth}
        try:
            rec["cls"] = c.ClassName
        except Exception:
            rec["cls"] = "?"
        try:
            rec["aid"] = c.AutomationId
        except Exception:
            rec["aid"] = "?"
        try:
            rec["type"] = c.ControlTypeName
        except Exception:
            rec["type"] = "?"
        try:
            n = c.Name
            rec["name"] = n[:160] if n else n
        except Exception:
            rec["name"] = "?"
        rec["rect"] = rect_of(c)
        nodes.append(rec)
        walk(c, depth + 1, nodes, limit)


def main():
    t0 = time.time()
    win = find_main_window()
    print("main window:", win.ClassName, rect_of(win), "handle=", hex(win.NativeWindowHandle or 0))
    nodes = [{
        "d": 0,
        "cls": win.ClassName,
        "aid": win.AutomationId,
        "type": win.ControlTypeName,
        "name": "main",
        "rect": rect_of(win),
    }]
    walk(win, 1, nodes, MAX_DEPTH)
    out = sys.argv[2] if len(sys.argv) > 2 else "tools/tree.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(nodes, f, ensure_ascii=False, indent=1)
    print(f"nodes={len(nodes)} elapsed={time.time()-t0:.1f}s -> {out}")

    seen = set()
    for r in nodes:
        sig = (r.get("cls"), r.get("aid"))
        if sig in seen:
            continue
        blob = " ".join(str(r.get(k) or "") for k in ("cls", "aid", "name", "type"))
        if any(k in blob for k in KEYS):
            seen.add(sig)
            print(f"{'  '*min(r['d'],10)}{r['cls']} | aid={r['aid']} | {r['type']} | {str(r['name'])[:70]} | {r['rect']}")


if __name__ == "__main__":
    main()
