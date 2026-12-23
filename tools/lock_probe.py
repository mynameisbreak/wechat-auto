import ctypes, ctypes.wintypes as w, subprocess
wtsapi=ctypes.windll.wtsapi32
class WTSINFOEX_LEVEL1(ctypes.Structure):
    _fields_=[("SessionId",w.ULONG),("SessionState",w.DWORD),("SessionFlags",w.LONG),
              ("WinStationName",w.WCHAR*33),("UserName",w.WCHAR*21),("DomainName",w.WCHAR*18),
              ("LogonTime",ctypes.c_longlong),("ConnectTime",ctypes.c_longlong),("DisconnectTime",ctypes.c_longlong),
              ("LastInputTime",ctypes.c_longlong),("CurrentTime",ctypes.c_longlong),("IncomingBytes",w.ULONG),
              ("OutgoingBytes",w.ULONG),("IncomingFrames",w.ULONG),("OutgoingFrames",w.ULONG)]
buf=ctypes.c_void_p(); n=w.DWORD()
ok=wtsapi.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, ctypes.byref(buf), ctypes.byref(n))
print("query ok", ok, "bytes", n.value)
data=ctypes.cast(buf, ctypes.POINTER(w.DWORD))
level=data[0]; print("level", level)
info=ctypes.cast(buf, ctypes.POINTER(WTSINFOEX_LEVEL1)).contents
print("state", info.SessionState, "(1=active) flags", info.SessionFlags, "(0=locked,1=unlocked) name", info.WinStationName, "user", info.UserName)
print(subprocess.run(["tasklist","/fi","imagename eq LogonUI.exe","/fo","csv"],capture_output=True,text=True).stdout)
print(subprocess.run(["query","user"],capture_output=True,text=True,shell=True).stdout)
