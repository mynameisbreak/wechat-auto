"""Windows 底层能力：后台点击、窗口枚举、坐标与光标工具。

设计约束（来自交接文档实测结论）：
  * 点击必须 SendMessageW 同步投递到顶层渲染窗口，PostMessage 会被 Qt 丢弃；
  * lparam 必须按客户区坐标打包成 32 位，且声明 argtypes，否则 OverflowError；
  * 全程不 SetCursorPos / 不 SetForegroundWindow / 不 SendInput。
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

# 进程做 DPI 感知：UIA 给的矩形是物理像素，若本进程不做感知，200% 缩放下
# GetWindowRect/SetWindowPos 的坐标会被虚拟化减半，挪回原位就会挪错地方。
# uiautomation 导入时也做同样的事（SetProcessDpiAwareness(2)），这里保持一致。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
except Exception:  # pragma: no cover
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

# --- 消息常量 ---
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_CLOSE = 0x0010
WM_SETTEXT = 0x000C
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E
WM_COMMAND = 0x0111
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
BM_CLICK = 0x00F5

SW_HIDE = 0
SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9
SW_SHOWNOACTIVATE = 4

# SetWindowPos：不提权也不抢焦点地改 z 序/位置
HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_NOOWNERZORDER = 0x0200

MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
VK_ESCAPE = 0x1B
VK_MENU = 0x12
VK_PAGEUP = 0x21
VK_PAGEDOWN = 0x22
VK_END = 0x23
VK_HOME = 0x24
VK_UP = 0x26
VK_DOWN = 0x28
KEYEVENTF_KEYUP = 0x0002

user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ScreenToClient.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
user32.SwitchToThisWindow.restype = None
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindowEnabled.argtypes = [wintypes.HWND]
user32.IsWindowEnabled.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL


class ScreenPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def pack_lparam(x: int, y: int) -> int:
    """把客户区坐标打包成鼠标消息的 32 位 lparam（先截断到 16 位有符号域）。"""
    x = int(x) & 0xFFFF
    y = int(y) & 0xFFFF
    return (y << 16) | x


def screen_to_client(hwnd: int, sx: int, sy: int) -> tuple[int, int]:
    pt = wintypes.POINT(int(sx), int(sy))
    if not user32.ScreenToClient(wintypes.HWND(hwnd), ctypes.byref(pt)):
        raise ctypes.WinError(ctypes.get_last_error())
    return pt.x, pt.y


def client_to_screen(hwnd: int, cx: int, cy: int) -> tuple[int, int]:
    pt = wintypes.POINT(int(cx), int(cy))
    if not user32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(pt)):
        raise ctypes.WinError(ctypes.get_last_error())
    return pt.x, pt.y


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
        raise ctypes.WinError(ctypes.get_last_error())
    return r.left, r.top, r.right, r.bottom


def class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def is_visible(hwnd: int) -> bool:
    return bool(user32.IsWindowVisible(wintypes.HWND(hwnd)))


def is_window(hwnd: int) -> bool:
    return bool(user32.IsWindow(wintypes.HWND(hwnd)))


def is_enabled(hwnd: int) -> bool:
    return bool(user32.IsWindowEnabled(wintypes.HWND(hwnd)))


def is_minimized(hwnd: int) -> bool:
    return bool(user32.IsIconic(wintypes.HWND(hwnd)))


def restore_window(hwnd: int) -> bool:
    """SW_RESTORE：把最小化窗口恢复出来（会改变用户可见状态，需谨慎调用）。"""
    return bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_RESTORE))


def minimize_window(hwnd: int) -> bool:
    return bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_MINIMIZE))


def maximize_window(hwnd: int) -> bool:
    """SW_MAXIMIZE：窗口尺寸过小（用户拖窄）或 restore 回来仍是小窗时用，能触发 Qt 重新布局。"""
    return bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_MAXIMIZE))


def show_no_activate(hwnd: int) -> bool:
    """SW_SHOWNOACTIVATE：显示窗口但不激活、不抢前台、不改 z 序。"""
    return bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_SHOWNOACTIVATE))


def hide_window(hwnd: int) -> bool:
    return bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_HIDE))


def send_to_bottom(hwnd: int) -> bool:
    """压到 z 序最底部：窗口仍可见（UIA 子树在），但被其它窗口挡住、也不获得焦点。"""
    return bool(
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_BOTTOM),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
        )
    )


def move_offscreen(hwnd: int, x: int = -32000, y: int = -32000) -> bool:
    """挪到虚拟桌面之外（仍 SWP_NOACTIVATE），用于原生文件对话框这类必须出现在屏幕上的窗口。"""
    return bool(
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(0),
            int(x),
            int(y),
            0,
            0,
            SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
        )
    )


def move_to(hwnd: int, x: int, y: int) -> bool:
    """同 move_offscreen，但坐标可指定（恢复原位用，配合 window_rect 记下的 l/t）。"""
    return move_offscreen(hwnd, x, y)


def cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def foreground_hwnd() -> int:
    return int(user32.GetForegroundWindow() or 0)


def bg_click(
    hwnd: int,
    sx: int,
    sy: int,
    *,
    button: str = "left",
    hover_s: float = 0.06,
    hold_s: float = 0.05,
    move_first: bool = True,
) -> None:
    """后台点击：同步投递鼠标消息到 hwnd 的客户区坐标（屏幕坐标入参）。"""
    cx, cy = screen_to_client(hwnd, sx, sy)
    lp = pack_lparam(cx, cy)
    if move_first:
        user32.SendMessageW(wintypes.HWND(hwnd), WM_MOUSEMOVE, 0, lp)
        if hover_s:
            time.sleep(hover_s)
    if button == "left":
        down, up, down_wp = WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON
    elif button == "right":
        down, up, down_wp = WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON
    else:
        raise ValueError(f"unsupported button: {button}")
    user32.SendMessageW(wintypes.HWND(hwnd), down, down_wp, lp)
    if hold_s:
        time.sleep(hold_s)
    user32.SendMessageW(wintypes.HWND(hwnd), up, 0, lp)


def bg_click_point(hwnd: int, point: tuple[int, int], **kw) -> None:
    bg_click(hwnd, point[0], point[1], **kw)


def bg_scroll(hwnd: int, sx: int, sy: int, clicks: int) -> None:
    """滚轮：>0 向上，<0 向下。部分 Qt 控件只认客户区消息。"""
    cx, cy = screen_to_client(hwnd, sx, sy)
    lp = pack_lparam(cx, cy)
    delta = 120 if clicks > 0 else -120
    for _ in range(abs(clicks)):
        wparam = (delta & 0xFFFF) << 16
        user32.SendMessageW(wintypes.HWND(hwnd), 0x020A, wparam, lp)
        time.sleep(0.02)


def close_window(hwnd: int) -> None:
    user32.PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)


def send_message(hwnd: int, msg: int, wparam: int = 0, lparam: int = 0) -> int:
    return int(user32.SendMessageW(wintypes.HWND(hwnd), int(msg), int(wparam), int(lparam)) or 0)


def set_window_text(hwnd: int, text: str) -> bool:
    """往控件塞文本（WM_SETTEXT）。原生 Edit/ComboBox 可用，Qt 自绘控件未必认。"""
    buf = ctypes.c_wchar_p(text)
    lp = ctypes.cast(buf, ctypes.c_void_p).value or 0
    res = user32.SendMessageW(wintypes.HWND(hwnd), WM_SETTEXT, 0, wintypes.LPARAM(lp))
    return bool(res)


def get_window_text(hwnd: int) -> str:
    n = int(user32.SendMessageW(wintypes.HWND(hwnd), WM_GETTEXTLENGTH, 0, 0) or 0)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.SendMessageW(wintypes.HWND(hwnd), WM_GETTEXT, n + 1, wintypes.LPARAM(ctypes.addressof(buf)))
    return buf.value


def set_foreground(hwnd: int) -> bool:
    return bool(user32.SetForegroundWindow(wintypes.HWND(hwnd)))


def restore_foreground(hwnd: int) -> bool:
    """把前台还给指定窗口：先 SetForegroundWindow，失败再 SwitchToThisWindow。"""
    if not hwnd or not is_window(hwnd):
        return False
    if foreground_hwnd() == hwnd:
        return True
    try:
        user32.SetForegroundWindow(wintypes.HWND(hwnd))
    except Exception:
        pass
    time.sleep(0.08)
    if foreground_hwnd() == hwnd:
        return True
    try:
        user32.SwitchToThisWindow(wintypes.HWND(hwnd), True)
    except Exception:
        pass
    time.sleep(0.08)
    if foreground_hwnd() == hwnd:
        return True
    # 系统有"前台锁"：刚点了别的窗口时，本进程 SetForegroundWindow 会被拒。
    # 发一个 Alt 按下/抬起拿回设置前台的权限再试（实测可用）。
    try:
        user32.keybd_event(VK_MENU, 0, 0, 0)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        user32.SetForegroundWindow(wintypes.HWND(hwnd))
    except Exception:
        pass
    time.sleep(0.08)
    return foreground_hwnd() == hwnd


def child_windows(hwnd: int) -> list[dict]:
    """枚举某窗口的直接+全部子窗口（含不可见），用于原生对话框兜底。"""
    out: list[dict] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(child, _lp):
        try:
            out.append(
                {
                    "hwnd": int(child),
                    "cls": class_name(child),
                    "title": window_title(child),
                    "visible": is_visible(child),
                    "rect": window_rect(child),
                }
            )
        except Exception:
            pass
        return True

    user32.EnumChildWindows.argtypes = [wintypes.HWND, proto, wintypes.LPARAM]
    user32.EnumChildWindows(wintypes.HWND(hwnd), proto(_cb), 0)
    return out


def top_windows() -> list[dict]:
    """枚举所有顶层窗口（含不可见），按 hwnd 升序。"""
    out: list[dict] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lp):
        try:
            out.append(
                {
                    "hwnd": int(hwnd),
                    "cls": class_name(hwnd),
                    "title": window_title(hwnd),
                    "pid": window_pid(hwnd),
                    "visible": is_visible(hwnd),
                    "rect": window_rect(hwnd),
                }
            )
        except Exception:
            pass
        return True

    user32.EnumWindows(proto(_cb), 0)
    return out


def windows_of_pid(pid: int, visible_only: bool = False) -> list[dict]:
    return [
        w
        for w in top_windows()
        if w["pid"] == pid and (w["visible"] or not visible_only)
    ]


def has_process(name_substr: str, *, exclude_pid: int = 0) -> bool:
    """是否存在进程名包含 name_substr（不区分大小写）的进程。

    用 Toolhelp 快照枚举进程名，不需要额外权限；用于在 attach 失败时区分
    「微信没运行」和「微信在运行但主窗口不可用」。
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    needle = name_substr.lower()
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return False
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            name = entry.szExeFile.lower()
            if needle in name and (not exclude_pid or entry.th32ProcessID != exclude_pid):
                return True
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        return False
    finally:
        kernel32.CloseHandle(snap)
