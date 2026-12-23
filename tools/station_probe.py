import ctypes, ctypes.wintypes as w, os, subprocess
u=ctypes.windll.user32; k=ctypes.windll.kernel32
t=k.GetCurrentProcessId()
sid=w.DWORD(); k.ProcessIdToSessionId(t, ctypes.byref(sid)); print("our pid",t,"session",sid.value)
for pid in (22900, 30460, 7436, 7680):
    s=w.DWORD(); k.ProcessIdToSessionId(pid, ctypes.byref(s)); print("pid",pid,"session",s.value)
ws=u.GetProcessWindowStation()
buf=ctypes.create_unicode_buffer(256); need=w.DWORD()
u.GetUserObjectInformationW(ws,2,buf,512,ctypes.byref(need))
print("window station", buf.value)
print("GetForegroundWindow", u.GetForegroundWindow())
gi=u.GetGUIThreadInfo
class GUITHREADINFO(ctypes.Structure):
    _fields_=[("cbSize",w.DWORD),("flags",w.DWORD),("hwndActive",w.HWND),("hwndFocus",w.HWND),("hwndCapture",w.HWND),("hwndMenuOwner",w.HWND),("hwndMoveSize",w.HWND),("hwndCaret",w.HWND),("rcCaret",w.RECT)]
tid=u.GetWindowThreadProcessId(w.HWND(395374), None)
info=GUITHREADINFO(); info.cbSize=ctypes.sizeof(GUITHREADINFO)
print("thread of DSH win", tid, "GetGUIThreadInfo", gi(tid, ctypes.byref(info)), "active", info.hwndActive, "focus", info.hwndFocus)
print(subprocess.run(["tasklist","/fi","pid eq 22900","/fo","csv"],capture_output=True,text=True).stdout)
