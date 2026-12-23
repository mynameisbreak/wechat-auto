"""探针：真实会话撤回（右键点在气泡本体上——自己的气泡是右对齐的，点行中心会落在空白处）。"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import selectors as S        # noqa: E402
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

TEXT = f"【撤回测试】{time.strftime('%H:%M:%S')}"
print("chat:", ui.current_chat(), "| send:", TEXT)
ui.set_input(TEXT)
ui.click_send()
time.sleep(1.3)

items = ui.read_items()
idx = None
for i in range(len(items) - 1, -1, -1):
    if items[i].kind == "text" and TEXT in items[i].text:
        idx = i
        break
print("idx:", idx, "items:", len(items))
if idx is None:
    raise SystemExit(1)

rect = items[idx].rect
print("row rect:", rect)
# 自己的气泡右对齐：取右边界内缩 140px
x = rect[2] - 140
y = (rect[1] + rect[3]) // 2
print("right-click point:", (x, y))

win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
time.sleep(0.2)
win32.set_foreground(ui.hwnd)
time.sleep(0.25)
win32.bg_click(ui.hwnd, x, y, button="right")
time.sleep(1.0)


def menu_items() -> list:
    out = []
    for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
        if C.ctrl_class(ctrl) in ("mmui::XMenuView", "mmui::XMenuCell") or C.ctrl_class(ctrl) == "mmui::XMenu":
            out.append((C.ctrl_class(ctrl), C.ctrl_name(ctrl).strip(), C.ctrl_rect(ctrl)))
    return out


mi = menu_items()
print("menu nodes:", len(mi))
for m in mi:
    print("   ", m)
if not mi:
    print("没弹出菜单")
    raise SystemExit(2)

target = None
for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
    if C.ctrl_class(ctrl) in ("mmui::XMenuView", "mmui::XMenuCell") and C.ctrl_name(ctrl).strip() in S.RECALL_MENU_LABELS:
        target = ctrl
        break
print("recall item:", C.describe(target) if target else None)
if target is None:
    win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
    raise SystemExit(3)

win32.bg_click(ui.hwnd, *C.center(C.ctrl_rect(target)))
time.sleep(0.9)

print("visible tops:", [(hex(w["hwnd"]), w["cls"], w["title"], w["rect"]) for w in win32.top_windows() if w["pid"] == ui.pid and w["visible"]])
cands = [(C.describe(c), C.ctrl_rect(c)) for c, _d in C.descendants(ui.main, max_depth=16, cap=8000)
         if C.ctrl_name(c).strip() in ("确定", "确认", "撤回")]
print("confirm candidates:", len(cands))
for c in cands[:5]:
    print("   ", c)
for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
    if C.ctrl_name(ctrl).strip() in ("确定", "确认"):
        win32.bg_click(ui.hwnd, *C.center(C.ctrl_rect(ctrl)))
        print("clicked confirm")
        break

time.sleep(2.5)
items2 = ui.read_items()
print("after:", len(items2))
for m in items2[-4:]:
    print("   ", m.kind, repr(m.text)[:40], "| raw:", repr(m.raw)[:50])
print("mark:", any(S.TEXT_RECALLED_MARK in (m.raw or "") or "撤回" in (m.text or "") for m in items2))
