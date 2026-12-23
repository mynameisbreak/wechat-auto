"""分阶段打印前台：open_chat / set_input / click_send / read_items 各步后 fg。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402

CHAT = sys.argv[1] if len(sys.argv) > 1 else "文件传输助手"
TEXT = sys.argv[2] if len(sys.argv) > 2 else f"后台发送验证 {time.strftime('%H%M%S')}"


def fg(tag: str) -> None:
    print(f"{tag:22s} fg={win32.foreground_hwnd()}")


def main() -> int:
    cfg = Config.load(ROOT / "config.example.toml")
    ui = WeChatUI(cfg)
    ui.attach()
    prev = win32.foreground_hwnd()
    fg("attach")
    if prev == ui.hwnd:
        print("SKIP: 微信在前台")
        return 2
    try:
        ui.show_window()
        fg("show_window")
        ui.ensure_chat(CHAT)
        fg("ensure_chat")
        ui.set_input(TEXT)
        fg("set_input")
        cur = win32.foreground_hwnd()
        if cur == ui.hwnd:
            ok = win32.restore_foreground(prev)
            print("restore_after_setinput", ok)
            fg("after restore")
        with ui.keep_focus():
            ui.set_input(TEXT + "b")
            fg("in keep_focus after set_input")
        fg("after keep_focus")
        with ui.keep_focus():
            ui.click_send()
        fg("click_send")
        time.sleep(0.8)
        fg("after 0.8s")
        items = ui.read_items()
        fg("read_items")
        print("last", [(m.kind, m.text[:20]) for m in items[-2:]])
        guard = getattr(ui, "_frida", None)
        blocked = guard.blocked() if guard else []
        print("guard blocked", len(blocked))
        return 0
    finally:
        ui.release()
        fg("release")


if __name__ == "__main__":
    raise SystemExit(main())