"""实机冒烟：只读探测，不发消息、不点任何东西。"""
import json
import sys

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto.config import Config          # noqa: E402
from wechat_auto.logutil import setup          # noqa: E402
from wechat_auto.ui.client import WeChatUI     # noqa: E402

setup("INFO")
cfg = Config.load()
ui = WeChatUI(cfg)
rep = ui.doctor_report()
print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
print("SESSION_NAMES:", ui.session_names()[:12])
print("CURRENT:", repr(ui.current_chat()), "KIND:", ui.chat_kind(), "COUNT:", ui.message_count())
for m in ui.read_items()[:10]:
    print(" item:", m.kind, "|", repr(m.text[:50]), "|", m.fp, "|", m.rect)
