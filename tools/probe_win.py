"""只读探针：微信顶层窗口清单 + 消息项内部结构（判断消息方向）。"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import uiautomation as auto
from wechat_auto import win32 as w

WECHAT_PID = 3672
MAIN_HWND = 197068


def dump_children(ctrl, depth, max_depth=3):
    out = []
    try:
        kids = ctrl.GetChildren()
    except Exception as e:
        return [("  " * depth + f"!! {e}")]
    for k in kids:
        try:
            rec = f"{'  '*depth}{k.ClassName} aid={k.AutomationId} {k.ControlTypeName} name={str(k.Name)[:50]!r}"
        except Exception as e:
            rec = f"{'  '*depth}? {e}"
        try:
            r = k.BoundingRectangle
            rec += f" rect=({r.left},{r.top},{r.right},{r.bottom})"
        except Exception:
            pass
        out.append(rec)
        if depth + 1 < max_depth:
            out.extend(dump_children(k, depth + 1, max_depth))
    return out


def find(ctrl, cls=None, aid=None, name=None, maxdepth=16):
    q = [(ctrl, 0)]
    while q:
        c, d = q.pop(0)
        if d > maxdepth:
            continue
        try:
            if ((cls is None or c.ClassName == cls)
                    and (aid is None or c.AutomationId == aid)
                    and (name is None or c.Name == name)):
                return c
        except Exception:
            pass
        try:
            for k in c.GetChildren():
                q.append((k, d + 1))
        except Exception:
            pass
    return None


def main():
    print("== 微信相关顶层窗口 ==")
    for win in w.windows_of_pid(WECHAT_PID):
        print(f"hwnd={win['hwnd']:>7} cls={win['cls']:<24} vis={win['visible']} rect={win['rect']} title={win['title']!r}")

    main_ctrl = auto.ControlFromHandle(MAIN_HWND)
    print("\n== 按钮定位 ==")
    for nm in ("发送", "发送文件", "快捷操作"):
        c = find(main_ctrl, name=nm)
        if c:
            r = c.BoundingRectangle
            print(f"{nm}: cls={c.ClassName} centre=({(r.left+r.right)//2},{(r.top+r.bottom)//2}) rect=({r.left},{r.top},{r.right},{r.bottom})")
        else:
            print(f"{nm}: 未找到")

    print("\n== 消息项内部结构 ==")
    lst = find(main_ctrl, aid="chat_message_list")
    if not lst:
        print("未找到 chat_message_list")
        return
    kids = lst.GetChildren()
    print(f"消息项数={len(kids)}")
    for i, item in enumerate(kids[-3:]):
        try:
            r = item.BoundingRectangle
            print(f"\n[{i}] {item.ClassName} name={str(item.Name)[:60]!r} rect=({r.left},{r.top},{r.right},{r.bottom})")
        except Exception as e:
            print(f"[{i}] 读取失败 {e}")
        for line in dump_children(item, 1, 3):
            print(line)


if __name__ == "__main__":
    main()
