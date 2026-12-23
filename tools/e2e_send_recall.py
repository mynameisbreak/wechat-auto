"""真机闭环：对指定会话发送一条新鲜文字并立即撤回，全程记录前台窗口。

用法（必须用装了 uiautomation 的 3.13 解释器）：
    python tools/e2e_send_recall.py [会话名] [文本]

判定：发送 ok、撤回 ok、目标文本在撤回后减少、出现「撤回了一条消息」提示、
且 foreground_hwnd() 全程不变成微信窗口 -> exit 0。
微信在前台时直接 SKIP（exit 2），不在用户眼前做实验。
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402
from wechat_auto.ui.recall import Recaller  # noqa: E402


class Log:
    def debug(self, *a, **k):
        pass

    def info(self, *a, **k):
        print("INFO", *a)

    def warning(self, *a, **k):
        print("WARN", *a)

    def error(self, *a, **k):
        print("ERR", *a)


def main() -> int:
    chat = sys.argv[1] if len(sys.argv) > 1 else "文件传输助手"
    text = sys.argv[2] if len(sys.argv) > 2 else f"撤回测试 {time.strftime('%H:%M:%S')}"

    cfg = Config.load(ROOT / "config.example.toml")
    if chat not in cfg.allow.chats:
        cfg.allow.chats.append(chat)

    ui = WeChatUI(cfg, logger=Log())
    ui.attach()
    before = win32.foreground_hwnd()
    if before == ui.hwnd:
        print("SKIP: 微信正在前台，不在用户眼前做实验")
        ui._stop_guard()
        return 2

    guard_before = None if ui._frida is None else ui._frida.blocked()
    send_err = recall_err = ""
    send_ok = recall_ok = None
    send_res = recall_res = None
    try:
        send_res = ui.send_text(chat, text, verify=True)
        send_ok = send_res.ok
    except Exception as exc:  # noqa: BLE001
        send_err = f"{type(exc).__name__}: {exc}"
    fg_after_send = win32.foreground_hwnd()

    if send_ok:
        try:
            recall_res = Recaller(ui, cfg, Log()).recall(chat, text=text, force=False)
            recall_ok = recall_res.ok
        except Exception as exc:  # noqa: BLE001
            recall_err = f"{type(exc).__name__}: {exc}"

    after = win32.foreground_hwnd()
    guard_after = None if ui._frida is None else ui._frida.blocked()
    rect_now = win32.window_rect(ui.hwnd) if win32.is_window(ui.hwnd) else None
    ui._stop_guard()
    ui.release()

    payload = {
        "chat": chat,
        "text": text,
        "send_ok": send_ok,
        "send_error": send_err,
        "recall_ok": recall_ok,
        "recall_error": recall_err,
        "recall_detail": None if recall_res is None else recall_res.detail,
        "steps": None if recall_res is None else recall_res.steps,
        "fg_before": before,
        "fg_after_send": fg_after_send,
        "fg_after": after,
        "wx_took_fg": ui.hwnd in (before, fg_after_send, after),
        "guard_before": guard_before,
        "guard_after": guard_after,
        "rect_before_release": rect_now,
        "rect_after_release": win32.window_rect(ui.hwnd) if win32.is_window(ui.hwnd) else None,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    out = ROOT / "logs" / "e2e_send_recall_last.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    good = bool(send_ok and recall_ok and not payload["wx_took_fg"])
    code = 0 if good else 1
    sys.stdout.flush()
    os._exit(code)  # frida 会话线程可能残留，硬退出避免脚本挂住


if __name__ == "__main__":
    raise SystemExit(main())
