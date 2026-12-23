"""探针4：精确找到气泡控件再右键（用 UIA 里的真实气泡 rect，而不是列表行 rect）。"""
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

TEXT = f"【wb 撤回测试】{time.strftime('%H:%M:%S')}"
ui.set_input(TEXT)
ui.click_send()
time.sleep(1.3)
print("sent:", TEXT)

lst = ui.messages_ctrl()
print("messages list:", C.describe(lst))

# 找名字包含 TEXT 或就是最近一条的控件
hits = []
for ctrl, depth in C.descendants(lst, max_depth=12, cap=6000):
    nm = C.ctrl_name(ctrl).strip()
    if TEXT in nm:
        hits.append((depth, C.ctrl_class(ctrl), C.ctrl_type(ctrl), nm[:40], C.ctrl_rect(ctrl)))
print("text hits:", len(hits))
for h in hits:
    print("   ", h)

# 也 dump 最后 15 个可见控件的 class，看气泡的真实类名
print("--- last controls in list ---")
ctl_pairs = list(C.descendants(lst, max_depth=12, cap=6000))
for ctrl, depth in ctl_pairs[-12:]:
    nm = C.ctrl_name(ctrl).strip()
    if nm:
        print(f"  d{depth} {C.ctrl_class(ctrl)} | {C.ctrl_type(ctrl)} | {nm[:36]!r} | {C.ctrl_rect(ctrl)}")

if hits:
    best = max(hits, key=lambda h: (h[4][1] if h[4] else 0))
    rect = best[4]
    x, y = C.center(rect)
    print("click bubble at", (x, y), "rect", rect)
    win32.set_foreground(ui.hwnd)
    time.sleep(0.25)
    win32.bg_click(ui.hwnd, x, y, button="right")
    time.sleep(1.0)
    menus = [(C.ctrl_class(c), C.ctrl_name(c).strip(), C.ctrl_rect(c))
             for c, _d in C.descendants(ui.main, max_depth=16, cap=8000)
             if C.ctrl_class(c) in ("mmui::XMenu", "mmui::XMenuView")]
    print("menu:", len(menus))
    for m in menus[:12]:
        print("   ", m)
    if not menus:
        win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
