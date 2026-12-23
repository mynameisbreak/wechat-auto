"""探针5：把气泡 ItemView 的内部子控件全 dump 出来，找真正的气泡矩形。"""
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

items = ui.read_items()
idx = len(items) - 1
row = items[idx]
print("last item:", row.kind, repr(row.text)[:40], row.rect)

lst = ui.messages_ctrl()
rows = [c for c in C.children(lst) if "ItemView" in C.ctrl_class(c)]
print("row controls:", len(rows))

target_row = None
for r in rows:
    nm = C.ctrl_name(r).strip()
    if row.text and row.text[:12] in nm:
        target_row = r
        break
if target_row is None and rows:
    target_row = rows[-1]
print("target row:", C.describe(target_row))

print("--- children of row ---")
for ctrl, depth in C.descendants(target_row, max_depth=8, cap=2000):
    print(f"  d{depth} {C.ctrl_class(ctrl)} | {C.ctrl_type(ctrl)} | {C.ctrl_name(ctrl).strip()[:30]!r} | {C.ctrl_rect(ctrl)}")

kids = C.children(target_row)
print("direct children:", len(kids))
for k in kids:
    print("   ", C.describe(k))

# 尝试最小子控件中心右键
best = None
for ctrl, _d in C.descendants(target_row, max_depth=8, cap=2000):
    r = C.ctrl_rect(ctrl)
    if r and r[2] > r[0] and r[3] > r[1]:
        if best is None or (r[2] - r[0]) < (best[1][2] - best[1][0]):
            best = (ctrl, r)
print("smallest ctrl:", C.describe(best[0]) if best else None, best[1] if best else None)

if best:
    x, y = C.center(best[1])
    print("right-click:", (x, y))
    win32.set_foreground(ui.hwnd)
    time.sleep(0.3)
    win32.bg_click(ui.hwnd, x, y, button="right")
    time.sleep(1.2)
    menus = [(C.ctrl_class(c), C.ctrl_name(c).strip(), C.ctrl_rect(c))
             for c, _d in C.descendants(ui.main, max_depth=16, cap=9000)
             if C.ctrl_class(c) in ("mmui::XMenu", "mmui::XMenuView")]
    print("menu:", len(menus))
    for m in menus[:14]:
        print("   ", m)
    if not menus:
        win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
