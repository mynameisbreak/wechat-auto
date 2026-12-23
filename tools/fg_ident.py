import ctypes, ctypes.wintypes as w, time
u=ctypes.windll.user32
h=1181712
buf=ctypes.create_unicode_buffer(512)
u.GetWindowTextW(h,buf,512); print("1181712 text:", repr(buf.value))
cb=ctypes.create_unicode_buffer(512); u.GetClassNameW(h,cb,512); print("1181712 class:", cb.value)
print("visible", u.IsWindowVisible(h))
pid=w.DWORD(); u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(pid)); print("pid", pid.value)
print("parent", u.GetParent(w.HWND(h)))
print("--- now try SetForegroundWindow on wechat main")
print("before fg", u.GetForegroundWindow())
print("SW ret", u.SetForegroundWindow(w.HWND(328558)))
time.sleep(0.8); print("after fg", u.GetForegroundWindow())
print("SW ret2", u.ShowWindow(w.HWND(328558), 9)); time.sleep(0.8); print("after show restore fg", u.GetForegroundWindow())
