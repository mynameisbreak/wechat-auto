"""probe6：对话框关闭后，文件是不是变成了「输入框里的待发送附件」？

背景：WM_SETTEXT / 逐字 WM_CHAR / BM_CLICK / WM_COMMAND(IDOK) 都能让对话框在
166–290ms 内关闭，但聊天消息数不变。三种可能：
  A 文件被挂到输入框（草稿区）成为附件芯片，还需要点「发送」；
  B 微信侧静默丢弃（可能有隐藏窗口/日志）；
  C 对话框以「取消」语义结束。
本 probe 在关闭对话框后 dump 输入框子树 + 发送按钮状态 + 微信 pid 的全部顶层窗口，
再等 3s 复看一次。
"""
import ctypes
import ctypes.wintypes as w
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
path = sys.argv[1]
u = ctypes.windll.user32
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u.IsWindow.argtypes = [w.HWND]
u.IsWindow.restype = w.BOOL


def pid_of(h):
    p = w.DWORD(0)
    u.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def tops(pid):
    out = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cb(h, _):
        if pid_of(h) == pid:
            out.append(int(h))
        return True

    u.EnumWindows(cb, 0)
    return out


def dump_input(tag):
    print(f"--- input area {tag}")
    ctrl = ui.input_ctrl()
    print("  input:", C.describe(ctrl), "value:", repr(ui.input_value()[:80]))
    try:
        kids = ctrl.GetChildren()
        print("  children:", len(kids))
        for k in kids[:20]:
            print("   ", C.describe(k))
    except Exception as exc:  # noqa: BLE001
        print("  children err:", exc)
    sb = ui.send_button()
    print("  send btn:", C.describe(sb), "enabled:", sb.IsEnabled)
    # 输入框上方是否有附件芯片区
    try:
        page = C.find_aid(ui.main, S.MESSAGE_PAGE_AID, max_depth=24)
        subs = C.descendants(page, max_depth=6, cap=200)
        names = [C.name(s) for s in subs if any(x in (C.name(s) or "") for x in ("上传", "文件", "取消", path.split("\\")[-1]))]
        print("  page hints:", names[:12])
    except Exception as exc:  # noqa: BLE001
        print("  page err:", exc)


was_min = win32.is_minimized(ui.hwnd)
if was_min:
    win32.restore_window(ui.hwnd)
    time.sleep(0.8)
print("was_minimized:", was_min, "rect:", win32.window_rect(ui.hwnd))

ui.ensure_chat("文件传输助手")
print("chat:", repr(ui.current_chat()), "items:", ui.message_count())

dlg = 0
try:
    dlg = fs.open_dialog()
    dlgc = fs._dialog_ctrl(dlg)
    edit = fs._filename_edit(dlgc)
    eh = int(getattr(edit, "NativeWindowHandle", 0) or 0)
    win32.set_window_text(eh, path)
    print("edit ok:", win32.get_window_text(eh) == path)
    btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
    hb = int(getattr(btn, "NativeWindowHandle", 0) or 0)

    t0 = time.perf_counter()
    win32.send_message(hb, win32.BM_CLICK, 0, 0)
    for _ in range(80):
        if not u.IsWindow(dlg):
            print("gone_ms:", int((time.perf_counter() - t0) * 1000))
            break
        time.sleep(0.05)
    print("alive:", bool(u.IsWindow(dlg)))

    dump_input("right after")
    for i in range(3):
        time.sleep(1.0)
        print(f"  +{i + 1}s items={ui.message_count()}")
    dump_input("after 3s")

    print("--- wechat top windows")
    for h in tops(pid_of(ui.hwnd)):
        print("   ", C.win_desc(h) if hasattr(C, "win_desc") else h)
    print("chat now:", repr(ui.current_chat()))
finally:
    if dlg and u.IsWindow(dlg):
        fs.dismiss_dialog(dlg)
    if was_min:
        win32.minimize_window(ui.hwnd)
        print("re-minimized")
