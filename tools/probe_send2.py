"""分步诊断：发文件时对话框到底做了什么。

打印：对话框句柄/位置、写入后的文件名回读、打开按钮启用状态、
BM_CLICK 后对话框消失耗时、之后消息窗口是否出现文件气泡。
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

setup("DEBUG")
cfg = Config.load()
cfg.allow.chats = ["文件传输助手"]
ui = WeChatUI(cfg)
fs = FileSender(ui, cfg)

path = sys.argv[1]
print("chat:", repr(ui.current_chat()), "items_before:", ui.message_count())

dlg = fs.open_dialog()
print("dialog:", dlg, win32.class_name(dlg), repr(win32.window_title(dlg)), win32.window_rect(dlg))
print("dialog enabled:", win32.is_enabled(dlg))
try:
    fill = fs._fill_path(dlg, path)
    print("fill:", fill)
    dlgc = fs._dialog_ctrl(dlg)
    edit = fs._filename_edit(dlgc)
    print("edit hwnd:", int(getattr(edit, "NativeWindowHandle", 0) or 0),
          "text:", repr(win32.get_window_text(int(getattr(edit, "NativeWindowHandle", 0) or 0))))
    btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
    hb = int(getattr(btn, "NativeWindowHandle", 0) or 0) if btn else 0
    print("open btn:", hb, repr(C.ctrl_name(btn)) if btn else None,
          "enabled:", win32.is_enabled(hb) if hb else None,
          "default:", win32.send_message(hb, 0x0400 + 0, 0, 0) if hb else None)

    t0 = time.perf_counter()
    win32.send_message(hb, win32.BM_CLICK)
    for _ in range(40):
        if not win32.is_window(dlg):
            break
        time.sleep(0.05)
    print("dialog gone after ms:", int((time.perf_counter() - t0) * 1000), "alive:", win32.is_window(dlg))

    time.sleep(2.0)
    print("items_after:", ui.message_count())
    for m in ui.read_items():
        print("  ", m.kind, "|", repr(m.raw[:60]), "| pending:", m.upload_pending)
finally:
    if win32.is_window(dlg):
        fs.dismiss_dialog(dlg)
        print("dismissed:", not win32.is_window(dlg))
