"""probe4：用 WM_CHAR 逐字「打字」到文件名框（模拟真人键盘），而不是 WM_SETTEXT。

目的：验证「对话框关闭却没发出文件」是否因为 WM_SETTEXT 只改文本、没触发
EN_CHANGE/CBN_EDITCHANGE，导致 shell 对话框内部缓存的文件名仍为空。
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
if was_min:
    win32.restore_window(hwnd)
    time.sleep(0.8)
print("hwnd", hwnd, "min:", was_min, "rect:", win32.window_rect(hwnd))
print("chat:", repr(ui.current_chat()), "items:", ui.message_count())

dlg = 0
try:
    dlg = fs.open_dialog()
    dlgc = fs._dialog_ctrl(dlg)
    edit = fs._filename_edit(dlgc)
    eh = int(getattr(edit, "NativeWindowHandle", 0) or 0)
    print("dialog", dlg, "edit hwnd", eh, "rect", win32.window_rect(eh))

    # 清空 + 逐字 WM_CHAR
    win32.set_window_text(eh, "")
    for ch in path:
        win32.send_message(eh, win32.WM_CHAR, ord(ch), 1)
        time.sleep(0.004)
    got = win32.get_window_text(eh)
    print("typed text:", repr(got), "match:", got.strip().lower() == path.lower())

    btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
    hb = int(getattr(btn, "NativeWindowHandle", 0) or 0)
    print("open btn enabled:", win32.is_enabled(hb))

    t0 = time.perf_counter()
    win32.send_message(hb, win32.BM_CLICK)
    gone = -1
    for _ in range(80):
        if not win32.is_window(dlg):
            gone = int((time.perf_counter() - t0) * 1000)
            break
        time.sleep(0.05)
    print("BM_CLICK gone_ms:", gone, "alive:", win32.is_window(dlg))

    base = ui.message_count()
    print("items right after:", base)
    for i in range(10):
        time.sleep(1.0)
        n = ui.message_count()
        print(f"  +{i + 1}s items={n}")
        if n > base:
            break
    for m in ui.read_items()[-3:]:
        print("   ", m.kind, "|", repr(m.raw[:70]))
finally:
    if dlg and win32.is_window(dlg):
        uia_btn = None
        try:
            dlgc = fs._dialog_ctrl(dlg)
            uia_btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
            print("dialog still open after BM_CLICK ...")
        except Exception as exc:  # noqa: BLE001
            print("fallback probe:", type(exc).__name__, exc)
        fs.dismiss_dialog(dlg)
    if was_min:
        win32.minimize_window(hwnd)
        print("re-minimized")
