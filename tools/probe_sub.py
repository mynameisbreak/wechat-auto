"""定向 UIA 子树探针：按类名/自动化 ID 定位后深挖，只读。"""
from __future__ import annotations

import json
import sys
import time

import uiautomation as auto

MAX_DEPTH = 25
MAX_NODES = 8000


def rect_of(ctrl):
    try:
        r = ctrl.BoundingRectangle
        if r.right == r.left and r.bottom == r.top:
            return None
        return [int(r.left), int(r.top), int(r.right), int(r.bottom)]
    except Exception:
        return None


def find(win, cls=None, aid=None, maxdepth=14):
    """BFS 找第一个匹配的控件。"""
    queue = [(win, 0)]
    while queue:
        c, d = queue.pop(0)
        if d > maxdepth:
            continue
        try:
            cc, aa = c.ClassName, c.AutomationId
        except Exception:
            continue
        if (cls is None or cc == cls) and (aid is None or aa == aid):
            if c is not win:
                return c
        try:
            kids = c.GetChildren()
        except Exception:
            kids = []
        for k in kids:
            queue.append((k, d + 1))
    return None


def dump(root, label):
    nodes = []
    t0 = time.time()

    def walk(c, depth, path):
        if len(nodes) >= MAX_NODES or depth > MAX_DEPTH:
            return
        rec = {"d": depth, "path": path}
        for attr, key in (("ClassName", "cls"), ("AutomationId", "aid"),
                          ("ControlTypeName", "type"), ("Name", "name")):
            try:
                v = getattr(c, attr)
                if attr == "Name" and v:
                    v = v[:200]
                rec[key] = v
            except Exception:
                rec[key] = "?"
        rec["rect"] = rect_of(c)
        nodes.append(rec)
        try:
            kids = c.GetChildren()
        except Exception as e:
            nodes.append({"d": depth + 1, "path": path, "err": f"children failed: {e}"})
            return
        for i, k in enumerate(kids):
            walk(k, depth + 1, f"{path}/{i}")

    walk(root, 0, label)
    return nodes, time.time() - t0


def summarize(nodes):
    for r in nodes:
        if "err" in r:
            print(f"{'  '*(r['d']%10)}!! {r['err']}")
            continue
        nm = (r.get("name") or "")
        print(f"{'  '*min(r['d'],14)}{r.get('cls')} | aid={r.get('aid')} | {r.get('type')} | {str(nm)[:60]} | {r.get('rect')}")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "messages"
    win = auto.ControlFromHandle(197068)
    if target == "sessions":
        root = find(win, cls="mmui::ChatMasterView")
    else:
        root = find(win, aid="chat_message_page")
    if root is None:
        raise SystemExit(f"未找到目标子树: {target}")
    nodes, el = dump(root, target)
    out = f"tools/sub_{target}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(nodes, f, ensure_ascii=False, indent=1)
    print(f"target={target} root={root.ClassName} nodes={len(nodes)} elapsed={el:.1f}s -> {out}")
    summarize(nodes)


if __name__ == "__main__":
    main()
