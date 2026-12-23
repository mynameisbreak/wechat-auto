"""真机端到端：后台发送一条文字，再读回来确认，全程记录前台窗口。

用法（必须用装了 uiautomation 的 3.13 解释器）：
    python tools/e2e_send.py [会话名] [文本]

判定：每一步前后 foreground_hwnd() 不变 -> ok；微信自己抢前台会被 frida guard
拦掉，所以 fg 变化就是 bug。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto import win32  # noqa: E402
from wechat_auto.cli import main  # noqa: E402

CFG = str(ROOT / "config.example.toml")


def run(args: list[str], tag: str) -> dict:
    before = win32.foreground_hwnd()
    t0 = time.perf_counter()
    code = main(["-c", CFG, *args])
    after = win32.foreground_hwnd()
    return {
        "tag": tag,
        "exit": code,
        "fg_before": before,
        "fg_after": after,
        "foreground_unchanged": before == after,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
    }


def main_() -> int:
    chat = sys.argv[1] if len(sys.argv) > 1 else "文件传输助手"
    text = sys.argv[2] if len(sys.argv) > 2 else f"后台发送验证 {time.strftime('%H%M%S')}"

    steps = [run(["send-text", chat, text, "--no-verify"], "send-text")]
    steps.append(run(["read", chat, "-n", "3", "--no-save"], "read"))

    print(json.dumps({"chat": chat, "text": text, "steps": steps}, ensure_ascii=False, indent=2))
    bad = [s["tag"] for s in steps if not s["foreground_unchanged"] or s["exit"] != 0]
    if bad:
        print(json.dumps({"failed_steps": bad}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main_())
