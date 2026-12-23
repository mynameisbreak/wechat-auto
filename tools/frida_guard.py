"""Prototype: keep WeChat in the background while the automation drives it.

Attaches to the WeChat UI process and neutralises the two things that drag it to
the foreground: SetForegroundWindow and activating ShowWindow commands.

    python tools/frida_guard.py --pid 30460 --probe
"""
import argparse
import ctypes
import ctypes.wintypes as w
import sys
import time

import frida

AGENT = r"""
const user32 = Process.findModuleByName('user32.dll');
if (!user32) { send({t: 'fatal', why: 'user32 missing'}); }
const pSetForegroundWindow = user32.getExportByName('SetForegroundWindow');
const pShowWindow = user32.getExportByName('ShowWindow');
const pSetActiveWindow = user32.getExportByName('SetActiveWindow');
const pGetClassNameW = user32.getExportByName('GetClassNameW');
const GetClassNameW = new NativeFunction(pGetClassNameW, 'int', ['pointer', 'pointer', 'int']);

function className(hwnd) {
  if (!hwnd || hwnd.isNull()) return '';
  const buf = Memory.alloc(512);
  const n = GetClassNameW(hwnd, buf, 200);
  return n > 0 ? buf.readUtf16String(n) : '';
}

let guard = false;
const log = [];
function note(kind, extra) {
  if (log.length < 400) { log.push(Object.assign({kind, at: Date.now()}, extra)); }
}

Interceptor.attach(pSetForegroundWindow, {
  onEnter(args) {
    const cls = className(args[0]);
    this.cls = cls;
    if (guard && cls.startsWith('Qt51514')) { this.block = true; note('setfg-blocked', {cls}); }
    else { note('setfg', {cls}); }
  },
  onLeave(ret) { if (this.block) { ret.replace(ptr(1)); } },
});

Interceptor.attach(pSetActiveWindow, {
  onEnter(args) {
    const cls = className(args[0]);
    if (guard && cls.startsWith('Qt51514')) { this.block = true; note('setactive-blocked', {cls}); }
    else { note('setactive', {cls}); }
  },
  onLeave(ret) { if (this.block) { ret.replace(ptr(0)); } },
});

const activating = {1: 4, 2: 7, 3: 4, 5: 4, 6: 7, 9: 4, 10: 4};
Interceptor.attach(pShowWindow, {
  onEnter(args) {
    const cmd = args[1].toInt32();
    this.cls = className(args[0]);
    if (guard && activating[cmd] !== undefined) {
      this.rewrote = true;
      note('show-rewrite', {cls: this.cls, from: cmd, to: activating[cmd]});
      args[1] = ptr(activating[cmd]);
    } else {
      note('show', {cls: this.cls, cmd});
    }
  },
});

rpc.exports = {
  guard: v => { guard = !!v; return guard; },
  dump: () => log.slice(),
  clear: () => { log.length = 0; return true; },
};
send({t: 'ready'});
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--probe", action="store_true", help="guard off, show window, report foreground")
    ap.add_argument("--hwnd", type=int, default=0)
    args = ap.parse_args()

    device = frida.get_local_device()
    session = device.attach(args.pid)
    script = session.create_script(AGENT)
    ready = []
    script.on("message", lambda m, d: ready.append(m) if m.get("type") == "send" else print("msg", m))
    script.load()
    time.sleep(0.4)
    print("agent:", ready)

    if args.probe:
        u = ctypes.windll.user32
        hwnd = args.hwnd
        fg = u.GetForegroundWindow()
        print("fg before", fg, "visible", bool(u.IsWindowVisible(hwnd)))
        print("guard on", script.exports_sync.guard(True))
        script.exports_sync.clear()
        u.ShowWindow(w.HWND(hwnd), 5)  # SW_SHOW, normally activating
        time.sleep(0.8)
        print("fg after show", u.GetForegroundWindow(), "same", u.GetForegroundWindow() == fg)
        print("visible", bool(u.IsWindowVisible(hwnd)))
        print("log", script.exports_sync.dump())
        u.ShowWindow(w.HWND(hwnd), 0)  # SW_HIDE
        time.sleep(0.3)
        print("hidden again, fg", u.GetForegroundWindow())

    script.unload()
    session.detach()
    return 0


if __name__ == "__main__":
    sys.exit(main())
