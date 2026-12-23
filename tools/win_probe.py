import ctypes
import ctypes.wintypes as w
import subprocess

u = ctypes.windll.user32
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]

out = subprocess.run(
    ["tasklist", "/FI", "IMAGENAME eq Weixin.exe", "/FO", "CSV", "/NH"],
    capture_output=True, text=True, encoding="mbcs",
).stdout
pids = set()
for line in out.splitlines():
    cells = [c.strip('"') for c in line.split('","')]
    if len(cells) > 1 and cells[1].isdigit():
        pids.add(int(cells[1]))
print("weixin pids", sorted(pids))

rows = []
PROTO = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def cb(h, _):
    pid = w.DWORD()
    u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value in pids:
        cls = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(h, cls, 256)
        title = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(h, title, 256)
        rows.append((h, cls.value, pid.value, bool(u.IsWindowVisible(h)), title.value[:30]))
    return True


u.EnumWindows(PROTO(cb), 0)
for r in sorted(rows, key=lambda x: -x[0])[:25]:
    print(r)
print(len(rows), "windows")
