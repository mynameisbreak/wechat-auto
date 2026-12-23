"""Manual: python tests/qt_menu_probe.py <PyQt5 python.exe>. Launcher requires pywin32 and PYTHONPATH=src."""
import json
import sys
from pathlib import Path


def experiment():
    from wechat_auto.background import desktops
    def check():
        current, active = desktops()
        if not current or not current.startswith('QtFixture_') or not active or current == active:
            raise RuntimeError('Expected an inactive fixture desktop')
    check()
    from PyQt5 import QtCore as C, QtWidgets as W, QtTest
    import ctypes
    app = W.QApplication([])
    check()
    user = ctypes.windll.user32
    user.GetActiveWindow.restype = ctypes.c_void_p
    parent = W.QWidget()
    parent.setWindowTitle('Qt local fixture')
    parent.resize(400, 250)
    parent.show()
    parent.activateWindow()
    QtTest.QTest.qWait(120)
    results = []
    for mode in ('popup', 'no_activate', 'direct'):
        check()
        menu = W.QMenu(parent)
        if mode == 'no_activate':
            menu.setAttribute(C.Qt.WA_ShowWithoutActivating, True)
            menu.setWindowFlag(C.Qt.WindowDoesNotAcceptFocus, True)
        action = menu.addAction('Local test')
        events = []
        menu.aboutToShow.connect(lambda: events.append('aboutToShow'))
        action.triggered.connect(lambda: events.append('triggered'))
        before = user.GetActiveWindow()
        if mode == 'direct':
            action.trigger()
        else:
            menu.popup(parent.mapToGlobal(C.QPoint(50, 50)))
        QtTest.QTest.qWait(120)
        visible = menu.isVisible()
        record = dict(mode=mode, qt_visible=visible, native_visible=bool(visible and user.IsWindowVisible(ctypes.c_void_p(int(menu.winId())))),
                      popup_owner=app.activePopupWidget() is menu, active_before=bool(before),
                      active_changed=before != user.GetActiveWindow(), events=list(events))
        results.append(record)
        menu.close()
        QtTest.QTest.qWait(60)
    parent.close()
    return dict(qt=C.qVersion(), results=results)


def launch(interpreter):
    import win32service, win32event, win32process, win32gui
    import subprocess, tempfile
    import uuid
    NAME = 'QtFixture_' + uuid.uuid4().hex
    desk = win32service.CreateDesktop(NAME, 0, 0x1ff, None)
    si = win32process.STARTUPINFO()
    si.lpDesktop = NAME
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'report.json'
        cmd = [interpreter, str(Path(__file__).resolve()), '--child', str(out)]
        fg = win32gui.GetForegroundWindow()
        ph = win32process.CreateProcess(interpreter, subprocess.list2cmdline(cmd), None, None, False, 0x08000000, None, None, si)[0]
        changes = 0
        for _ in range(1500):
            done = win32event.WaitForSingleObject(ph, 10) == 0
            changes += win32gui.GetForegroundWindow() != fg
            if done:
                break
        else:
            win32process.TerminateProcess(ph, 2)
            raise TimeoutError('Qt fixture did not exit')
        print('foreground differing samples:', changes)
        if out.exists():
            print(out.read_text('utf8'))
        return win32process.GetExitCodeProcess(ph)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        import traceback
        try:
            Path(sys.argv[2]).write_text(json.dumps(experiment(), indent=2), 'utf8')
        except Exception:
            Path(sys.argv[2]).write_text(traceback.format_exc(), 'utf8')
            raise
    else:
        sys.exit(launch(sys.argv[1]))
