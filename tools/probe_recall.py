"""探针：完整撤回流程（菜单在主窗口子树的 mmui::XMenu 里，不是新顶层窗口）。"""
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

TEXT = f"【wb 撤回测试】{time.strftime('%H:%M:%S')}"
print("send:", TEXT)
ui.set_input(TEXT)
ui.click_send()
time.sleep(1.2)

items = ui.read_items()
idx = None
for i in range(len(items) - 1, -1, -1):
    if items[i].kind == "text" and TEXT in items[i].text:
        idx = i
        break
print("found idx:", idx, "items:", len(items))
if idx is None:
    print("发送后没读到，退出")
    raise SystemExit(1)

x, y = C.center(items[idx].rect)
print("bubble rect:", items[idx].rect, "point:", (x, y))

# 关掉可能的残留菜单
win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
time.sleep(0.3)

win32.set_foreground(ui.hwnd)
time.sleep(0.3)
win32.bg_click(ui.hwnd, x, y, button="right")
time.sleep(1.0)


def find_menu() -> list:
    out = []
    for ctrl, depth in C.descendants(ui.main, max_depth=16, cap=8000):
        cls = C.ctrl_class(ctrl)
        if cls in ("mmui::XMenu", "mmui::XMenuView"):
            out.append((depth, cls, C.ctrl_name(ctrl).strip(), C.ctrl_rect(ctrl)))
    return out


menu = find_menu()
print("menu nodes:", len(menu))
for m in menu:
    print("   ", m)
if not menu:
    print("右键没弹出菜单")
    raise SystemExit(2)

# 点「撤回」
target = None
for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
    if C.ctrl_class(ctrl) in ("mmui::XMenuView", "mmui::XMenuCell") and C.ctrl_name(ctrl).strip() in S.RECALL_MENU_LABELS:
        target = ctrl
        break
print("recall item:", C.describe(target) if target else None)
if target is None:
    win32.send_message(ui.hwnd, 0x0100, 0x1B, 0)
    raise SystemExit(3)

r = C.ctrl_rect(target)
win32.bg_click(ui.hwnd, *C.center(r))
time.sleep(0.8)

# 可能有确认框（mmui::XDialog / 新顶层 #32770）
print("windows after click:", [(hex(w["hwnd"]), w["cls"], w["title"]) for w in win32.top_windows() if w["pid"] == ui.pid and w["visible"]])
for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
    nm = C.ctrl_name(ctrl).strip()
    if nm in ("确定", "确认", "撤回"):
        print("  confirm candidate:", C.describe(ctrl))

for ctrl, _d in C.descendants(ui.main, max_depth=16, cap=8000):
    if C.ctrl_name(ctrl).strip() in ("确定", "确认"):
        rr = C.ctrl_rect(ctrl)
        if rr:
            print("click confirm:", C.describe(ctrl))
            win32.bg_click(ui.hwnd, *C.center(rr))
            break

time.sleep(2.5)
items2 = ui.read_items()
print("after items:", len(items2))
for m in items2[-4:]:
    print("   ", m.kind, m.direction, repr(m.text)[:50], "| raw:", repr(m.raw)[:40])
mark = any(S.TEXT_RECALLED_MARK in (m.raw or "") or "撤回" in (m.text or "") for m in items2)
print("recalled mark found:", mark)
