"""探针：后台点「发送文件」→ dump 文件对话框结构 → 立即取消。

只读探测，不上传任何文件。
"""
import json
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import selectors as S, win32          # noqa: E402
from wechat_auto.config import Config                  # noqa: E402
from wechat_auto.logutil import setup                  # noqa: E402
from wechat_auto.ui import controls as C               # noqa: E402
from wechat_auto.ui._uia import auto                    # noqa: E402
from wechat_auto.ui.client import WeChatUI              # noqa: E402
from wechat_auto.ui.files import FileSender             # noqa: E402

setup("INFO")
cfg = Config.load()
ui = WeChatUI(cfg)
fs = FileSender(ui, cfg)

print("focus_before:", win32.foreground_hwnd(), "cursor:", win32.cursor_pos())
hwnd = fs.open_dialog()
print("dialog_hwnd:", hwnd, win32.class_name(hwnd), repr(win32.window_title(hwnd)), win32.window_rect(hwnd))
print("focus_after_open:", win32.foreground_hwnd())


def dump(ctrl, depth=0, max_depth=5, cap=[140]):
    if depth > max_depth or cap[0] <= 0:
        return
    for child in C.children(ctrl):
        cap[0] -= 1
        print("  " * depth + C.describe(child))
        dump(child, depth + 1, max_depth, cap)


print("--- UIA tree of dialog ---")
dlg = auto().ControlFromHandle(hwnd)
dump(dlg, 1, 5)
print("--- native child windows ---")
for w in win32.child_windows(hwnd):
    print(f"  {w['cls']!r} title={w['title']!r} visible={w['visible']} rect={w['rect']}")

time.sleep(0.3)
fs.dismiss_dialog(hwnd)
time.sleep(0.4)
print("after dismiss is_window:", win32.is_window(hwnd))
print("focus_end:", win32.foreground_hwnd())
