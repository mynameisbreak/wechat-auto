import sys,sysconfig
sys.path.insert(0, r"D:\codenote\wechat_auto\src")
from pathlib import Path
from wechat_auto import win32
from wechat_auto.config import Config
from wechat_auto.ui.client import WeChatUI
cfg = Config.load(Path(r"D:\codenote\wechat_auto\config.example.toml"))
ui = WeChatUI(cfg)
ui.attach()
print("hwnd", ui.hwnd, "pid", ui.pid, "visible", win32.is_visible(ui.hwnd), "rect", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())
print("frida", type(ui._frida).__name__ if ui._frida else None)
print("blocked", ui._frida.blocked() if ui._frida else None)
ui.release()
