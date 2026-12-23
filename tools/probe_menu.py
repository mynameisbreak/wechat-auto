"""探针：右键消息气泡后，菜单到底在哪儿（新顶层窗口？主窗口子树？）"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                 # noqa: E402
from wechat_auto.config import Config         # noqa: E402
from wechat_auto.logutil import setup         # noqa: E402
from wechat_auto.ui import controls as C      # noqa: E402
from wechat_auto.ui.client import WeChatUI    # noqa: E402

setup("INFO")
cfg = Config.load()
CHAT = "文件传输助手"
cfg.allow.chats = [CHAT]

ui = WeChatUI(cfg)
ui.attach()
ui.ensure_ready()
ui.ensure_chat(CHAT, force=True)
print("cur_chat:", ui.current_chat(), "pid:", ui.pid)

items = ui.read_items()
print("items:", len(items))
for i, m in enumerate(items):
    print(f"  [{i}] {m.kind:6s} dir={m.direction} {m.text[:40]!r}")

idx = None
for i in range(len(items) - 1, -1, -1):
    if items[i].kind == "text" and items[i].direction is True:
        idx = i
        break
if idx is None:
    for i in range(len(items) - 1, -1, -1):
        if items[i].kind in ("text", "bubble"):
            idx = i
            break
print("pick idx:", idx, repr(items[idx].text)[:40] if idx is not None else None)

before_tops = {w["hwnd"] for w in ui.top_windows()}
print("top_before:", [hex(h) for h in before_tops])

point = C.center(items[idx].rect)
print("right click at:", point)
with ui.keep_focus():
    win32.bg_click(ui.hwnd, point[0], point[1], button="right")
time.sleep(0.9)

print("--- top-level windows of wechat pid ---")
for w in ui.top_windows():
    print(
        f"  {hex(w['hwnd'])} new={w['hwnd'] not in before_tops} "
        f"cls={w['cls']!r} title={w['title']!r} rect={w['rect']}"
    )

print("--- child (popup) HWNDs of main ---")
for w in win32.child_windows(ui.hwnd):
    if w["visible"]:
        print(f"  {hex(w['hwnd'])} cls={w['cls']!r} title={w['title']!r} rect={w['rect']}")

print("--- main-window UIA: menu-ish nodes ---")
root = ui.main
found = 0
for ctrl, depth in C.descendants(root, max_depth=16):
    cls = C.ctrl_class(ctrl)
    name = C.ctrl_name(ctrl)
    if ("Menu" in cls) or ("Popup" in cls) or ("撤回" in name) or ("复制" in name) or ("转发" in name):
        print(f"  d{depth} {C.describe(ctrl)}")
        found += 1
        if found >= 40:
            break
print("menu-ish found:", found)

print("--- also try: separate UIA windows rooted at each popup hwnd ---")
for w in win32.child_windows(ui.hwnd):
    if not w["visible"]:
        continue
    ctrl = ui.ctrl_from_handle(w["hwnd"])
    if ctrl is None:
        continue
    n = 0
    for sub, depth in C.descendants(ctrl, max_depth=10, cap=2000):
        nm = C.ctrl_name(sub).strip()
        if nm:
            print(f"    [{w['cls']}] d{depth} {C.describe(sub)}")
            n += 1
            if n >= 15:
                break

# 关菜单
win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
win32.send_message(ui.hwnd, 0x0101, 0x1B, 0)
