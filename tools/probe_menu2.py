"""探针2：右键菜单的几种触发方式，哪种能弹出 mmui 菜单。"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                 # noqa: E402
from wechat_auto.config import Config         # noqa: E402
from wechat_auto.logutil import setup         # noqa: E402
from wechat_auto.ui import controls as C      # noqa: E402
from wechat_auto.ui.client import WeChatUI    # noqa: E402

WM_CONTEXTMENU = 0x007B
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101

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
while idx >= 0 and items[idx].kind not in ("text", "bubble"):
    idx -= 1
print("target:", idx, repr(items[idx].text)[:40], "rect:", items[idx].rect)
x, y = C.center(items[idx].rect)
print("point:", (x, y), "client:", win32.screen_to_client(ui.hwnd, x, y))


def scan(tag: str) -> int:
    """统计主窗口子树里可见的 menu 节点。"""
    hits = []
    for ctrl, depth in C.descendants(ui.main, max_depth=16, cap=6000):
        cls = C.ctrl_class(ctrl)
        nm = C.ctrl_name(ctrl)
        if "Menu" in cls or "Popup" in cls:
            rect = C.ctrl_rect(ctrl)
            if rect is None:
                continue
            hits.append((depth, cls, nm[:30], rect))
    print(f"[{tag}] menu nodes: {len(hits)}")
    for h in hits[:12]:
        print("   ", h)
    return len(hits)


def esc() -> None:
    win32.send_message(ui.hwnd, WM_KEYDOWN, 0x1B, 0)
    win32.send_message(ui.hwnd, WM_KEYUP, 0x1B, 0)
    time.sleep(0.4)


# 1) 先激活再右键
print("--- strategy 1: SetForegroundWindow + bg right click")
win32.set_foreground(ui.hwnd)
time.sleep(0.35)
win32.bg_click(ui.hwnd, x, y, button="right")
time.sleep(0.9)
n1 = scan("fg+rightclick")
if n1:
    esc()

# 2) WM_CONTEXTMENU（lParam = 屏幕坐标）
print("--- strategy 2: WM_CONTEXTMENU with screen coords")
lp = win32.pack_lparam(x, y)
win32.send_message(ui.hwnd, WM_CONTEXTMENU, ui.hwnd, lp)
time.sleep(0.9)
n2 = scan("contextmenu")
if n2:
    esc()

# 3) 右键 + WM_CONTEXTMENU 组合，且先点一下气泡左键
print("--- strategy 3: left click bubble then right click")
win32.bg_click(ui.hwnd, x, y, button="left")
time.sleep(0.3)
win32.bg_click(ui.hwnd, x, y, button="right")
time.sleep(1.0)
n3 = scan("click+rightclick")
if n3:
    esc()

# 4) 检查是否有新的 popup 顶层窗口（含不可见）
print("--- top windows after attempts ---")
for w in win32.top_windows():
    if w["pid"] == 30460:
        print("  ", hex(w["hwnd"]), w["cls"], repr(w["title"]), w["rect"], "vis", w["visible"])

print("result:", {"fg_right": n1, "contextmenu": n2, "click_right": n3})
esc()
