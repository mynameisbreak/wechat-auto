"""探针3：验证右键机制——先右击会话列表项（应有菜单），再右击消息气泡（投给渲染子窗口）。"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                 # noqa: E402
from wechat_auto.config import Config         # noqa: E402
from wechat_auto.logutil import setup         # noqa: E402
from wechat_auto.ui import controls as C      # noqa: E402
from wechat_auto.ui.client import WeChatUI    # noqa: E402

WM_CONTEXTMENU = 0x007B
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
MK_RBUTTON = 0x0002

setup("INFO")
cfg = Config.load()
CHAT = "文件传输助手"
cfg.allow.chats = [CHAT]
ui = WeChatUI(cfg)
ui.attach()
ui.ensure_ready()


def scan(tag: str) -> int:
    hits = []
    for ctrl, depth in C.descendants(ui.main, max_depth=16, cap=8000):
        cls = C.ctrl_class(ctrl)
        nm = C.ctrl_name(ctrl).strip()
        rect = C.ctrl_rect(ctrl)
        if rect is None:
            continue
        if "Menu" in cls or "Popup" in cls or nm in ("撤回", "复制", "转发", "删除", "置顶", "取消置顶"):
            hits.append((depth, cls, nm[:24], rect))
    print(f"[{tag}] hits: {len(hits)}")
    for h in hits[:15]:
        print("   ", h)
    return len(hits)


def esc() -> None:
    win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
    win32.send_message(ui.hwnd, 0x0101, 0x1B, 0)
    time.sleep(0.5)


# A. 右击会话列表里任意一项
lst = ui.session_list_ctrl()
cells = [c for c in C.children(lst) if C.ctrl_aid(c).startswith("session_item_")]
print("cells:", len(cells))
if cells:
    r = C.ctrl_rect(cells[0])
    p = C.center(r)
    print("A right-click session:", cells[0].Name if hasattr(cells[0], "Name") else "", p)
    win32.bg_click(ui.hwnd, p[0], p[1], button="right")
    time.sleep(0.9)
    na = scan("session-rightclick")
    if na:
        esc()

# B. 右击消息气泡，但把消息投给渲染子窗口
ui.ensure_chat(CHAT, force=True)
items = ui.read_items()
idx = len(items) - 1
while idx >= 0 and items[idx].kind not in ("text", "bubble", "file"):
    idx -= 1
x, y = C.center(items[idx].rect)
print("B bubble:", idx, items[idx].kind, repr(items[idx].text)[:24], (x, y))

sub = None
for w in win32.child_windows(ui.hwnd):
    if w["cls"] == "MMUIRenderSubWindowHW":
        sub = w["hwnd"]
        break
print("render subwindow:", hex(sub) if sub else None)

if sub:
    cx, cy = win32.screen_to_client(sub, x, y)
    print("client in subwindow:", (cx, cy))
    lp = win32.pack_lparam(cx, cy)
    win32.send_message(sub, WM_RBUTTONDOWN, MK_RBUTTON, lp)
    time.sleep(0.08)
    win32.send_message(sub, WM_RBUTTONUP, 0, lp)
    time.sleep(1.0)
    nb = scan("subwindow-rightclick")
    if nb:
        esc()
    # B2: WM_CONTEXTMENU 给子窗口
    win32.send_message(sub, WM_CONTEXTMENU, sub, win32.pack_lparam(x, y))
    time.sleep(1.0)
    nc = scan("subwindow-contextmenu")
    if nc:
        esc()
else:
    nb = nc = 0

print("result:", {"session_right": na if cells else 0, "sub_right": nb, "sub_ctx": nc})
esc()
