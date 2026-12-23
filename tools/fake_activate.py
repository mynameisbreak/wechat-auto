import ctypes, ctypes.wintypes as w, time
u=ctypes.windll.user32
h=w.HWND(328558)
WM_ACTIVATE=0x0006; WM_SETFOCUS=0x0007; WM_NCACTIVATE=0x0086; WM_ACTIVATEAPP=0x001C
print("post WM_ACTIVATE", u.PostMessageW(h, WM_ACTIVATE, 1, 0))
print("post WM_NCACTIVATE", u.PostMessageW(h, WM_NCACTIVATE, 1, 0))
print("post WM_ACTIVATEAPP", u.PostMessageW(h, WM_ACTIVATEAPP, 1, 0))
print("post WM_SETFOCUS", u.PostMessageW(h, WM_SETFOCUS, 0, 0))
time.sleep(1.0)
print("fg still", u.GetForegroundWindow())
