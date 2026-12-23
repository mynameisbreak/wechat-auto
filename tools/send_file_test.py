"""实机验证：后台发文件到「文件传输助手」。"""
import json
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                          # noqa: E402
from wechat_auto.config import Config                  # noqa: E402
from wechat_auto.logutil import setup                  # noqa: E402
from wechat_auto.ui.client import WeChatUI              # noqa: E402
from wechat_auto.ui.files import FileSender             # noqa: E402

setup("INFO")
cfg = Config.load()
CHAT = "文件传输助手"
cfg.allow.chats = [CHAT]

ui = WeChatUI(cfg)
fs = FileSender(ui, cfg)

path = sys.argv[1]
print("focus_before:", win32.foreground_hwnd(), "cursor:", win32.cursor_pos())
t0 = time.perf_counter()
try:
    rep = fs.send(CHAT, [path], verify=True)
    print("REPORT:", json.dumps(rep.as_dict(), ensure_ascii=False))
    print("ok_elapsed_ms:", int((time.perf_counter() - t0) * 1000))
except Exception as exc:  # noqa: BLE001
    print("FAILED:", type(exc).__name__, exc)
    raise
finally:
    print("focus_after:", win32.foreground_hwnd(), "cursor:", win32.cursor_pos())
    try:
        for m in ui.read_items(chat=CHAT)[-6:]:
            print(" item:", m.kind, "|", repr(m.text[:40]), "| pending:", m.upload_pending)
    except Exception as exc:  # noqa: BLE001
        print("read_items failed:", exc)
