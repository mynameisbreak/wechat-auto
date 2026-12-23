"""诊断：后台点击搜索框 + 投递 WM_CHAR 是否触发微信搜索过滤。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.config import Config  # noqa: E402
from wechat_auto.ui import controls as C  # noqa: E402
from wechat_auto.ui.client import WeChatUI  # noqa: E402


def main() -> int:
    cfg = Config.load(ROOT / "config.example.toml")
    ui = WeChatUI(cfg)
    ui.attach()
    fg0 = win32.foreground_hwnd()
    print("fg0", fg0, "hwnd", ui.hwnd)
    if fg0 == ui.hwnd:
        print("SKIP: 微信在前台")
        return 2
    ui.show_window()
    try:
        edit = ui.search_edit()
        rect = C.ctrl_rect(edit)
        print("edit rect", rect, "cx", C.center(rect))
        win32.bg_click(ui.hwnd, *C.center(rect))
        time.sleep(0.4)
        print("fg after click", win32.foreground_hwnd())
        text = "文件传输助手"
        for ch in text:
            win32.send_message(ui.hwnd, win32.WM_CHAR, ord(ch), 0)
            time.sleep(0.06)
        time.sleep(0.9)
        vp = edit.GetValuePattern()
        print("value", repr(vp.Value if vp else None))
        rows = ui.list_sessions()
        print("rows", len(rows), [s.name for s in rows][:8])
        print("fg after typing", win32.foreground_hwnd())
        # 清空：全选删除
        win32.send_message(ui.hwnd, win32.WM_KEYDOWN, 0x41, 0)   # 'A' (无 Ctrl 修饰，可能无效)
        return 0
    finally:
        ui.release()
        print("released", win32.window_rect(ui.hwnd), "fg", win32.foreground_hwnd())


if __name__ == "__main__":
    raise SystemExit(main())