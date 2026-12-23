# -*- coding: utf-8 -*-
"""Recon: attach to WeChat, list Qt modules and locate QApplication::topLevelWidgets."""
import sys, json, time
import frida

PID = int(sys.argv[1]) if len(sys.argv) > 1 else 30460

SRC = r"""
const result = { mods: [], exports: {} };
const wanted = [];
Process.enumerateModules().forEach(function (m) {
  const n = m.name.toLowerCase();
  if (n.indexOf('qt') === 0 || n.indexOf('wechat') >= 0 || n.indexOf('mm') === 0 || n.indexOf('wc') === 0) {
    result.mods.push({ name: m.name, base: m.base.toString(), size: m.size, path: m.path });
    if (n.indexOf('qt5widgets') >= 0 || n.indexOf('qt6widgets') >= 0 || n.indexOf('qt5core') >= 0 || n.indexOf('qt6core') >= 0) wanted.push(m.name);
  }
});
wanted.forEach(function (name) {
  const mod = Process.findModuleByName(name);
  if (!mod) return;
  const hits = [];
  try {
    mod.enumerateExports().forEach(function (e) {
      const s = e.name;
      if (s.indexOf('topLevelWidgets') >= 0 || s.indexOf('instance@QApplication') >= 0 ||
          s.indexOf('objectName') >= 0 || s.indexOf('className') >= 0 ||
          s.indexOf('postEvent') >= 0 || s.indexOf('qApp') >= 0) {
        hits.push({ name: s, addr: e.address.toString(), type: e.type });
      }
    });
  } catch (err) { hits.push({ error: String(err) }); }
  result.exports[name] = hits.slice(0, 40);
});
send(result);
"""

session = frida.attach(PID)
script = session.create_script("setImmediate(function(){" + SRC + "});")
data = {}
def on_message(msg, blob):
    if msg.get("type") == "send":
        data.update(msg["payload"])
    else:
        print("MSG", json.dumps(msg)[:400])
script.on("message", on_message)
script.load()
for _ in range(100):
    if data:
        break
    time.sleep(0.1)
session.detach()

print("modules matched:", len(data.get("mods", [])))
for m in data.get("mods", [])[:40]:
    print("  ", m["name"], m["base"], m["size"])
print()
for mod, hits in data.get("exports", {}).items():
    print("== exports", mod)
    for h in hits:
        print("   ", h)
