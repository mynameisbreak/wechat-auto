"""诊断：发文件后消息窗口里到底有没有新气泡（含滚动到底再读）。"""
import sys
import time

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto import win32                       # noqa: E402
from wechat_auto.config import Config               # noqa: E402
from wechat_auto.logutil import setup               # noqa: E402
from wechat_auto.ui import controls as C            # noqa: E402
from wechat_auto.ui.client import WeChatUI           # noqa: E402

setup("INFO")
cfg = Config.load()
ui = WeChatUI(cfg)
print("chat:", repr(ui.current_chat()), "kind:", ui.chat_kind(), "count:", ui.message_count())


def dump(tag: str) -> None:
    print(f"--- {tag} ---")
    for m in ui.read_items()[:]:
        print(f"  {m.kind:6s} | {m.raw.splitlines()[0][:44]!r:48s} | rect={m.rect}")


dump("as-is")
lst = ui.messages_ctrl()
rect = C.ctrl_rect(lst)
print("list rect:", rect)
pt = C.center(rect)
if pt:
    win32.bg_scroll(ui.hwnd, pt[0], pt[1], -6)
    time.sleep(0.8)
    dump("after scroll down")
print("windows:")
for w in win32.windows_of_pid(win32.window_pid(ui.hwnd), visible_only=True):
    print("  ", w["hwnd"], w["cls"], repr(w["title"]), w["rect"])
