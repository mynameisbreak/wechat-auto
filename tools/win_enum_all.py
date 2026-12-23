import ctypes, ctypes.wintypes as w
u=ctypes.windll.user32; k=ctypes.windll.kernel32
EnumWindows=u.EnumWindows
proc=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
rows=[]
def cb(h,l):
    n=ctypes.create_unicode_buffer(300); u.GetWindowTextW(h,n,300)
    c=ctypes.create_unicode_buffer(300); u.GetClassNameW(h,c,300)
    pid=w.DWORD(); u.GetWindowThreadProcessId(h,ctypes.byref(pid))
    r=w.RECT(); u.GetWindowRect(h,ctypes.byref(r))
    rows.append((h,c.value,n.value,pid.value,bool(u.IsWindowVisible(h)),bool(u.IsIconic(h)),r.left,r.top,r.right,r.bottom))
    return True
EnumWindows(proc(cb),0)
print("total",len(rows),"visible",sum(1 for r in rows if r[4]))
for r in sorted(rows,key=lambda x:-x[4]):
    if r[4] or 'Qt51514' in r[1] or 'Shell' in r[1] or 'Progman' in r[1]:
        print(f"hwnd={r[0]:>9} vis={int(r[4])} icon={int(r[5])} pid={r[3]:>6} cls={r[1][:46]:<46} title={r[2][:40]!r} rect=({r[6]},{r[7]},{r[8]},{r[9]})")
