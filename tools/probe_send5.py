"""probe5：定位对话框归属进程，并用 WM_COMMAND(IDOK) 代替 BM_CLICK 确认。

问题：对话框能关（166ms）但文件没发出。
分支假设：
  H1 按钮 BM_CLICK 没走对话框的 BN_CLICKED 通路 → 改用 WM_COMMAND(MAKEWPARAM(1,0), btn)
     直接给对话框发通知；
  H2 对话框不属于微信进程 → 返回结果无人接收；
  H3 关闭其实是「取消」语义（无错误框、无草稿）。
本 probe 打印 pid/owner/parent 链 + WM_COMMAND 结果 + 关闭后 6s 内新增窗口与消息数。
"""
import ctypes
import ctypes.wintypes as w
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import selectors as S, win32            # noqa: E402
from wechat_auto.config import Config                    # noqa: E402
from wechat_auto.logutil import setup                    # noqa: E402
from wechat_auto.ui.client import WeChatUI               # noqa: E402
from wechat_auto.ui.files import FileSender               # noqa: E402

setup("WARNING")
cfg = Config.load()
cfg.allow.chats = ["文件传输助手"]
ui = WeChatUI(cfg)
fs = FileSender(ui, cfg)
hwnd = ui.hwnd
path = sys.argv[1]

u = ctypes.windll.user32
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u.GetWindowThreadProcessId.restype = w.DWORD
u.GetParent.argtypes = [w.HWND]
u.GetParent.restype = w.HWND
u.GetWindow.argtypes = [w.HWND, w.UINT]
u.GetWindow.restype = w.HWND
u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u.GetClassNameW.restype = ctypes.c_int
u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
u.GetWindowTextW.restype = ctypes.c_int
u.IsWindow.argtypes = [w.HWND]
u.IsWindow.restype = w.BOOL
u.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM), w.LPARAM]


def pid_of(h):
    p = w.DWORD(0)
    u.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def who(h):
    if not h:
        return "<null>"
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(h, buf, 256)
    cls = buf.value
    u.GetWindowTextW(h, buf, 256)
    return f"0x{h:X} pid={pid_of(h)} cls={cls!r} title={buf.value!r}"


def all_windows():
    out = set()

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cb(h, _):
        out.add(int(h))
        return True

    u.EnumWindows(cb, 0)
    return out


print("main:", who(hwnd))
main_pid = pid_of(hwnd)
print("main pid:", main_pid)

was_min = win32.is_minimized(hwnd)
if was_min:
    win32.restore_window(hwnd)
    time.sleep(0.8)

dlg = 0
try:
    dlg = fs.open_dialog()
    print("dialog:", who(dlg))
    print("  dlg pid == main pid:", pid_of(dlg) == main_pid)
    print("  owner:", who(u.GetWindow(dlg, 4)))       # GW_OWNER
    print("  parent:", who(u.GetParent(dlg)))

    dlgc = fs._dialog_ctrl(dlg)
    edit = fs._filename_edit(dlgc)
    eh = int(getattr(edit, "NativeWindowHandle", 0) or 0)
    win32.set_window_text(eh, path)
    print("edit text ok:", win32.get_window_text(eh) == path)
    print("  edit:", who(eh), "parent:", who(u.GetParent(eh)),
          "grandparent:", who(u.GetParent(u.GetParent(eh))))

    btn = fs._dialog_button(dlgc, S.OPEN_BUTTON_NAMES, S.DIALOG_BUTTON_AID_OPEN)
    hb = int(getattr(btn, "NativeWindowHandle", 0) or 0)
    print("open btn:", who(hb), "enabled:", win32.is_enabled(hb))

    before = all_windows()

    t0 = time.perf_counter()
    win32.send_message(dlg, win32.WM_COMMAND, 1, hb)   # MAKEWPARAM(IDOK, BN_CLICKED)
    gone = -1
    for _ in range(80):
        if not u.IsWindow(dlg):
            gone = int((time.perf_counter() - t0) * 1000)
            break
        time.sleep(0.05)
    print("WM_COMMAND gone_ms:", gone, "alive:", bool(u.IsWindow(dlg)))

    base = ui.message_count()
    print("items:", base)
    for i in range(6):
        time.sleep(1.0)
        print(f"  +{i + 1}s items={ui.message_count()}")

    for h in sorted(all_windows() - before)[:12]:
        print("   new:", who(h))
    print("current chat:", repr(ui.current_chat()), "count:", ui.message_count())
finally:
    if dlg and u.IsWindow(dlg):
        fs.dismiss_dialog(dlg)
    if was_min:
        win32.minimize_window(hwnd)
        print("re-minimized")
