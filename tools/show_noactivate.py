import ctypes, ctypes.wintypes as w, time
u=ctypes.windll.user32
h=328558
print("before fg", u.GetForegroundWindow(), "vis", u.IsWindowVisible(h))
u.ShowWindow(w.HWND(h), 4)
time.sleep(1.5)
print("after  fg", u.GetForegroundWindow(), "vis", u.IsWindowVisible(h))
