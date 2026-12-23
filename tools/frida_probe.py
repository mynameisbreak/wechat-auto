"""Read-only Frida attach probe: does the WeChat UI process allow instrumentation?

Usage: python tools/frida_probe.py [pid]
Prints process arch, module presence and whether the setup entry points exist.
Nothing is hooked or called; the session is detached immediately after.
"""
import sys
import time

import frida


def main(pid: int) -> int:
    device = frida.get_local_device()
    print("frida", frida.__version__, "device", device.id)
    session = device.attach(pid)
    print("attached to", pid)
    try:
        script = session.create_script(
            """
            const u32 = Process.findModuleByName('user32.dll');
            const exportOf = (mod, name) => {
              if (!mod) return null;
              return (typeof mod.findExportByName === 'function')
                ? !!mod.findExportByName(name)
                : !!mod.getExportByName(name);
            };
            const names = Process.enumerateModules().map(m => m.name);
            const out = {
              arch: Process.arch,
              pointerSize: Process.pointerSize,
              modules: names.length,
              qt: names.filter(n => n.toLowerCase().includes('qt')),
              wx: names.filter(n => /mmui|wx|wechat|weixin/i.test(n)).slice(0, 20),
              msgbox: exportOf(u32, 'MessageBoxW'),
              setfg: exportOf(u32, 'SetForegroundWindow'),
              setactive: exportOf(u32, 'SetActiveWindow'),
              showw: exportOf(u32, 'ShowWindow'),
              setwineventhook: exportOf(u32, 'SetWinEventHook'),
              trap: typeof Process.setExceptionHandler,
            };
            send(out);
            """
        )
        script.on("message", lambda message, data: print("message:", message))
        script.load()
        time.sleep(0.6)
        script.unload()
    finally:
        session.detach()
        print("detached")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 30460))
