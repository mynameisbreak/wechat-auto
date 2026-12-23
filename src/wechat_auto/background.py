"""Windows 独立桌面。启动器使用 pywin32，UIA 子进程只依赖 ctypes。"""
import argparse
import ctypes as c
import subprocess
import sys
import tempfile
from pathlib import Path

from .errors import GuardBlockedError

NAME = 'WeChatAutoPrivate'
active = False


def desktops():
    u = c.WinDLL('user32', use_last_error=True)
    u.GetThreadDesktop.restype = u.OpenInputDesktop.restype = c.c_void_p
    def name(h):
        buf = c.create_unicode_buffer(256)
        if h and u.GetUserObjectInformationW(c.c_void_p(h), 2, buf, c.sizeof(buf), c.byref(c.c_ulong())):
            return buf.value
    current = name(u.GetThreadDesktop(c.windll.kernel32.GetCurrentThreadId()))
    h = u.OpenInputDesktop(0, False, 1)
    try:
        return current, name(h)
    finally:
        if h:
            u.CloseDesktop(c.c_void_p(h))


def local_windows():
    from .win32 import top_windows
    return {w['hwnd'] for w in top_windows()}


def check(hwnd=None):
    current, visible = desktops()
    if current != NAME or not visible or visible.casefold() == NAME.casefold():
        raise GuardBlockedError('未确认独立桌面处于后台，已停止。')
    if hwnd is not None and hwnd not in local_windows():
        raise GuardBlockedError('窗口不属于独立桌面，已停止。')


def worker(args):
    global active
    from .cli import main
    check()
    active = True
    try:
        return main(args)
    finally:
        active = False


def launch():
    import win32service, win32process, win32event, win32gui
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', default=sys.executable, help='装有 UIA 的 Python')
    parser.add_argument('action', choices=['probe', 'start', 'login', 'run'])
    parser.add_argument('args', nargs=argparse.REMAINDER)
    opt = parser.parse_args()
    # 持有句柄到命令结束，防止登录切换和消息操作并行。
    import win32api
    mutex = win32event.CreateMutex(None, False, 'Local\\WeChatAutoPrivateCommand')
    if win32api.GetLastError() == 183:
        parser.error('独立桌面任务正在运行，请稍后重试。')
    desk = win32service.CreateDesktop(NAME, 0, 0x1ff, None)
    si = win32process.STARTUPINFO()
    si.lpDesktop = NAME
    def spawn(cmd):
        return win32process.CreateProcess(cmd[0], subprocess.list2cmdline(cmd), None, None,
                                          False, 0x08000000, None, None, si)[0]
    if opt.action == 'login':
        import time
        if desktops() != ('Default', 'Default'):
            parser.error('请从活动的 Default 桌面执行')
        if not any(win32gui.IsWindowVisible(int(h)) and win32gui.GetClassName(int(h)).startswith('Qt')
                   for h in desk.EnumDesktopWindows()):
            parser.error('独立桌面尚无可见 Qt 窗口')
        original = win32service.OpenInputDesktop(0, False, 0x101)
        print('手动登录：显示独立桌面 45 秒，请勿关闭终端。', flush=True)
        try:
            desk.SwitchDesktop()
            time.sleep(45)
        finally:
            if desktops()[1] == NAME:
                original.SwitchDesktop()
        return 0
    if opt.action == 'start':
        if len(opt.args) != 1 or Path(opt.args[0]).name.lower() != 'weixin.exe':
            parser.error('start 后指定 Weixin.exe 的完整路径')
        if subprocess.check_output(['tasklist','/FI','IMAGENAME eq Weixin.exe','/NH']).lower().find(b'weixin.exe') >= 0:
            parser.error('检测到微信已运行，请手动退出后启动，以免唤起原窗口。')
        exe = str(Path(opt.args[0]).resolve(strict=True))
        proc = spawn([exe])
        import time
        for _ in range(100):
            if any(win32gui.GetClassName(int(h)).startswith('Qt') and win32gui.IsWindowVisible(int(h))
                   for h in desk.EnumDesktopWindows()):
                print('独立桌面已出现 Qt 窗口，登录状态请用 run doctor 检查。')
                return 0
            time.sleep(.15)
        print('未确认独立窗口，未重试。', file=sys.stderr)
        return 2
    if opt.action == 'run' and not opt.args:
        parser.error('run 后指定 CLI 命令')
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'result.txt'
        code = ('import sys;sys.stdout=sys.stderr=open(sys.argv[1],"w",encoding="utf8",buffering=1);'
                'from wechat_auto import background as bg;')
        if opt.action == 'probe':
            code += ('bg.check();import ctypes as c,time;u=c.windll.user32;u.CreateWindowExW.restype=c.c_void_p;'
                     'h=u.CreateWindowExW(0,"STATIC","WeChatAutoProbe",0x10cf0000,0,0,300,200,0,0,0,None);'
                     'bg.check(h);print(bg.desktops(),h);time.sleep(.5)')
        else:
            code += 'sys.exit(bg.worker(sys.argv[2:]))'
        fg = win32gui.GetForegroundWindow()
        proc = spawn([opt.python, '-c', code, str(out), *opt.args])
        stable = True
        while win32event.WaitForSingleObject(proc, 20) == 258:
            stable &= fg == win32gui.GetForegroundWindow()
        if out.exists():
            print(out.read_text('utf8'), end='')
        if opt.action == 'probe':
            print('foreground_stable:', stable and fg == win32gui.GetForegroundWindow())
        return win32process.GetExitCodeProcess(proc)


if __name__ == '__main__':
    sys.exit(launch())
