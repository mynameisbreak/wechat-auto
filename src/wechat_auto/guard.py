"""在微信进程内挂一层 Frida guard：阻止它把自己激活到前台。

只有在装了 frida 的解释器里才生效（缺库时 start() 返回 None，调用方照常工作）。
真正需要拦的动作就两类：SetForegroundWindow / SetActiveWindow，以及会激活的
ShowWindow 命令（SW_SHOW / SW_RESTORE / SW_MAXIMIZE ... 改写成对应的 NOACTIVATE 版本）。
"""
from __future__ import annotations

from typing import Any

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
  },
  onLeave(ret) { if (this.block) { ret.replace(ptr(1)); } },
});

Interceptor.attach(pSetActiveWindow, {
  onEnter(args) {
    const cls = className(args[0]);
    if (guard && cls.startsWith('Qt51514')) { this.block = true; note('setactive-blocked', {cls}); }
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
    }
  },
});

// SetWindowPos 不带 SWP_NOACTIVATE 时一样会把窗口顶到前台（Qt 点完会话常走这条）。
const pSetWindowPos = user32.getExportByName('SetWindowPos');
Interceptor.attach(pSetWindowPos, {
  onEnter(args) {
    const cls = className(args[0]);
    if (!guard || !cls.startsWith('Qt51514')) return;
    const flags = args[5].toUInt32();
    if ((flags & 0x0010) === 0) {
      note('setpos-noactivate', {cls, flags});
      args[5] = ptr((flags | 0x0010) >>> 0);
    }
  },
});

// BringWindowToTop 没有"非激活"变体，只能整条挡掉。
const pBringWindowToTop = user32.getExportByName('BringWindowToTop');
const origBringWindowToTop = new NativeFunction(pBringWindowToTop, 'int', ['pointer']);
Interceptor.replace(pBringWindowToTop, new NativeCallback(function (hwnd) {
  const cls = className(hwnd);
  if (guard && cls.startsWith('Qt51514')) {
    note('bring-blocked', {cls});
    return 1;
  }
  return origBringWindowToTop(hwnd);
}, 'int', ['pointer']));

rpc.exports = {
  guard: v => { guard = !!v; return guard; },
  dump: () => log.slice(),
  clear: () => { log.length = 0; return true; },
};
send({t: 'ready'});
"""


class Guard:
    def __init__(self, pid: int, session: Any, script: Any) -> None:
        self.pid = pid
        self._session = session
        self._script = script
        self._closed = False

    def blocked(self) -> list[dict[str, Any]]:
        """本次会话里被拦下来的激活动作。"""
        if self._closed:
            return []
        try:
            return list(self._script.exports_sync.dump())
        except Exception:
            return []

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._script.unload()
        except Exception:
            pass
        try:
            self._session.detach()
        except Exception:
            pass


def start(pid: int, logger: Any | None = None) -> Guard | None:
    """给 pid 挂 guard；缺 frida、attach 失败都返回 None（不抛错）。"""
    if not pid:
        return None
    try:
        import frida  # 只有装了 frida 的解释器才有
    except Exception as exc:  # pragma: no cover - 取决于运行环境
        if logger is not None:
            logger.debug("未启用 Frida guard（%s）", exc)
        return None
    try:
        session = frida.get_local_device().attach(int(pid))
        script = session.create_script(AGENT)
        script.load()
        script.exports_sync.guard(True)
        script.exports_sync.clear()
    except Exception as exc:  # pragma: no cover - 取决于运行环境
        if logger is not None:
            logger.debug("Frida guard 挂载失败：%s", exc)
        return None
    if logger is not None:
        logger.debug("Frida guard 已挂到 pid=%s", pid)
    return Guard(pid, session, script)
