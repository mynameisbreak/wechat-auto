import ctypes, ctypes.wintypes as w, subprocess, sys
u=ctypes.windll.user32; k=ctypes.windll.kernel32
u.GetForegroundWindow.restype=w.HWND
print("fg", u.GetForegroundWindow())
print("active window per thread:", u.GetActiveWindow())
d=u.OpenInputDesktop(0,False,0x0100)
print("OpenInputDesktop", d)
if d:
    n=ctypes.create_unicode_buffer(256); need=w.DWORD()
    u.GetUserObjectInformationW(d,2,n,512,ctypes.byref(need))
    print("input desktop name", n.value)
    k.CloseDesktop(d)
tid=k.GetCurrentThreadId(); td=u.GetThreadDesktop(tid)
n2=ctypes.create_unicode_buffer(256)
u.GetUserObjectInformationW(td,2,n2,512,ctypes.byref(need))
print("our thread desktop", n2.value, td)
print("session id", k.WTSGetActiveConsoleSessionId())
import os; print("pid", os.getpid())
out=subprocess.run(["query","session"],capture_output=True,text=True)
print(out.stdout)
