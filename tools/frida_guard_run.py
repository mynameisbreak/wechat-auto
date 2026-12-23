"""长时间挂住 Frida guard：把微信进程里的抢前台调用压住，直到超时或进程被杀。

    python tools/frida_guard_run.py --pid 21980 --seconds 30

标准输出会打印 agent 就绪与拦截日志（结束时）。
"""
import argparse
import json
import sys
import time

import frida  # 只在 3.14 解释器里有

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from frida_guard import AGENT  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    device = frida.get_local_device()
    session = device.attach(args.pid)
    script = session.create_script(AGENT)
    msgs: list = []
    script.on("message", lambda m, d: msgs.append(m))
    script.load()
    time.sleep(0.4)
    if not args.quiet:
        print("agent ready", msgs[-1] if msgs else None, flush=True)
    script.exports_sync.guard(True)
    script.exports_sync.clear()
    print("GUARD_ON", flush=True)
    try:
        time.sleep(max(0.0, args.seconds))
    finally:
        log = script.exports_sync.dump()
        for row in log:
            print(json.dumps(row, ensure_ascii=False), flush=True)
        print("GUARD_OFF", flush=True)
        script.unload()
        session.detach()
    return 0


if __name__ == "__main__":
    sys.exit(main())
