"""实机验证：后台发文字到「文件传输助手」（ValuePattern + 点发送），并自证未抢焦点。"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                              # noqa: E402
from wechat_auto.config import Config                      # noqa: E402
from wechat_auto.logutil import setup                      # noqa: E402
from wechat_auto.ui.client import WeChatUI                 # noqa: E402

setup("INFO")
cfg = Config.load()
CHAT = "文件传输助手"
cfg.allow.chats = [CHAT]

ui = WeChatUI(cfg)
ui.attach()

fg0, cur0 = win32.foreground_hwnd(), win32.cursor_pos()
print("main:", hex(ui.main.NativeWindowHandle), "cur_chat:", ui.current_chat())
print("focus_before:", fg0, "cursor:", cur0)

text = sys.argv[1] if len(sys.argv) > 1 else "【wxbg 发文字验证】后台 SetValue + 点发送"

t0 = time.perf_counter()
try:
    res = ui.send_text(CHAT, text, verify=True)
    print("RESULT:", res.as_dict())
except Exception as exc:  # noqa: BLE001
    print("FAILED:", type(exc).__name__, exc)

print("elapsed_ms:", int((time.perf_counter() - t0) * 1000))
fg1, cur1 = win32.foreground_hwnd(), win32.cursor_pos()
print("focus_after:", fg1, "cursor:", cur1)
print("focus_unchanged:", fg0 == fg1, "cursor_unchanged:", cur0 == cur1)

print("--- tail messages ---")
for m in ui.read_items()[-6:]:
    print(" ", m.kind, "|", repr(m.text)[:70], "|", m.sender_or_empty if hasattr(m, "sender_or_empty") else "")
