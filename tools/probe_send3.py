"""验证后台发文件的「确认」环节：到底哪一步把文件弄丢了。

流程：恢复窗口 → 点发送文件 → 填路径 → 打印打开按钮状态 → BM_CLICK →
观察对话框是否消失、消息是否出现。结束时把窗口重新最小化（保持原状态）。
"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import selectors as S, win32            # noqa: E402
from wechat_auto.config import Config                    # noqa: E402
from wechat_auto.logutil import setup                    # noqa: E402
from wechat_auto.ui import controls as C                 # noqa: E402
from wechat_auto.ui.client import WeChatUI               # noqa: E402
from wechat_auto.ui.files import FileSender               # noqa: E402

setup("WARNING")
cfg = Config.load()
cfg.allow.chats = ["文件传输助手"]
ui = WeChatUI(cfg)
fs = FileSender(ui, cfg)
hwnd = ui.hwnd
path = sys.argv[1]

was_min = win32.is_minimized(hwnd)
print("was_minimized:", was_min, "rect:", win32.window_rect(hwnd))
if was_min:
    win32.restore_window(hwnd)
    time.sleep(0.8)
print("after restore rect:", win32.window_rect(hwnd), "visible:", win32.is_visible(hwnd))
print("chat:", repr(ui.current_chat()), "items:", ui.message_count())

dlg = 0
try:
    dlg = fs.open_dialog()
    print("dialog:", dlg, repr(win32.window_title(dlg)), win32.window_rect(dlg))
    fill = fs._fill_path(dlg, path)
    dlgc = fs._dialog_ctrl(dlg)
    edit = fs._filename_edit(dlgc)
    eh = int(getattr(edit, "NativeWindowHandle", 0) or 0)
    print("fill:", fill, "| edit text:", repr(win32.get_window_text(eh)))
    combo = C.find(dlgc, lambda c: C.ctrl_type(c) == "ComboBoxControl", max_depth=14)
    ch = int(getattr(combo, "NativeWindowHandle", 0) or 0)
    print("combo text:", repr(win32.get_window_text(ch)))

    btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
    hb = int(getattr(btn, "NativeWindowHandle", 0) or 0)
    print("open btn hwnd:", hb, "enabled:", win32.is_enabled(hb), "visible:", win32.is_visible(hb))

    t0 = time.perf_counter()
    win32.send_message(hb, win32.BM_CLICK)
    gone_ms = -1
    for _ in range(60):
        if not win32.is_window(dlg):
            gone_ms = int((time.perf_counter() - t0) * 1000)
            break
        time.sleep(0.05)
    print("BM_CLICK -> dialog gone ms:", gone_ms, "alive:", win32.is_window(dlg))
    if win32.is_window(dlg):
        print("按钮会不会没被点到？改用 WM_COMMAND IDOK(lparam=btn)")
        win32.send_message(dlg, win32.WM_COMMAND, S.IDOK, hb)
        for _ in range(60):
            if not win32.is_window(dlg):
                print("WM_COMMAND 关了 dialog")
                break
            time.sleep(0.05)
    time.sleep(2.5)
    print("items after:", ui.message_count())
    for m in ui.read_items()[-4:]:
        print("  ", m.kind, "|", repr(m.raw[:60]))
finally:
    if dlg and win32.is_window(dlg):
        fs.dismiss_dialog(dlg)
        print("dismissed:", not win32.is_window(dlg))
    if was_min:
        win32.minimize_window(hwnd)
        print("re-minimized:", win32.is_minimized(hwnd))
