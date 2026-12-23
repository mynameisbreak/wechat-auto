"""探针6：用正式 Recaller 在 文件传输助手 上端到端撤回。"""
import json
import sys

sys.path.insert(0, r"D:\codenote\wechat_auto\src")

from wechat_auto.config import Config            # noqa: E402
from wechat_auto.logutil import setup           # noqa: E402
from wechat_auto.ui.client import WeChatUI       # noqa: E402
from wechat_auto.ui.recall import Recaller       # noqa: E402

setup("INFO")
cfg = Config.load()
CHAT = "文件传输助手"
cfg.allow.chats = [CHAT]

ui = WeChatUI(cfg)
ui.attach()
ui.ensure_ready()

text = f"【撤回测试】{(__import__('datetime').datetime.now()):%H:%M:%S}"
res = ui.send_text(CHAT, text)
print("send:", res.ok, res.method, text)

r = Recaller(ui, cfg)
out = r.recall(CHAT)
print(json.dumps(out.as_dict(), ensure_ascii=False, indent=2))
