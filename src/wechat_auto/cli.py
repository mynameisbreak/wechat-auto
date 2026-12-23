"""命令行入口：wechat-auto <命令> [参数]

通过 UIA 和窗口消息操作微信，部分动作可能激活窗口。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .config import Config
from .errors import WeChatError
from .logutil import get as get_logger, setup as setup_log
from .services import Service


def _dump(obj: Any) -> None:
    if hasattr(obj, "as_dict"):
        obj = obj.as_dict()
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wechat-auto", description="微信 4.x 后台自动化（可能激活窗口）")
    p.add_argument("-c", "--config", help="配置文件路径（默认 ./config.toml）")
    p.add_argument("-v", "--version", action="version", version=f"wechat-auto {__version__}")
    p.add_argument("--dry-run", action="store_true", help="只做检查，不真正发送")
    sub = p.add_subparsers(dest="cmd", required=True)

    p.add_argument('--quiet-ui', action='store_true', help='只使用当前会话直接动作，不回退到点击')
    p.add_argument('--no-activate', dest='no_activate', action='store_true', default=None,
                   help='显示微信时不抢前台（默认取配置，通常已开）')
    p.add_argument('--activate', dest='no_activate', action='store_false',
                   help='允许激活微信窗口（旧行为）')
    p.add_argument('--offscreen', dest='offscreen', action='store_true', default=None,
                   help='把微信窗口挪到屏幕外（默认取配置，通常已开）')
    p.add_argument('--no-offscreen', dest='offscreen', action='store_false',
                   help='不挪出屏幕，只压到 z 序最底')
    sub.add_parser('quiet-probe', help='只读检查当前窗口直接动作')
    sub.add_parser("doctor", help="自检：窗口/控件/配置")

    s = sub.add_parser("sessions", help="列出会话")
    s.add_argument("--json", action="store_true")

    st = sub.add_parser("send-text", help="发文字")
    st.add_argument("chat")
    st.add_argument("text")
    st.add_argument("--no-verify", action="store_true")
    st.add_argument("--force", action="store_true")

    sf = sub.add_parser("send-file", help="发文件")
    sf.add_argument("chat")
    sf.add_argument("paths", nargs="+")
    sf.add_argument("--no-verify", action="store_true")
    sf.add_argument("--force", action="store_true")

    rd = sub.add_parser("read", help="读消息（并落库）")
    rd.add_argument("chat")
    rd.add_argument("-n", "--limit", type=int, default=50)
    rd.add_argument("--no-save", action="store_true")

    rp = sub.add_parser("reply", help="按规则自动回复")
    rp.add_argument("chats", nargs="*", help="目标会话（默认取 allow.chats）")
    rp.add_argument("--loop", action="store_true", help="持续轮询")
    rp.add_argument("--rounds", type=int, default=None)
    rp.add_argument("--interval", type=float, default=None)

    rc = sub.add_parser("recall", help="撤回自己发的消息")
    rc.add_argument("chat")
    rc.add_argument("--force", action="store_true")
    target = rc.add_mutually_exclusive_group()
    target.add_argument("--text", default=None)
    target.add_argument("--index", type=int, default=None)

    ro = sub.add_parser("roster", help="名录：会话/通讯录/群成员/用户信息")
    ro.add_argument("what", choices=["sessions", "contacts", "members", "profile", "raw"])
    ro.add_argument("--depth", type=int, default=6)
    ro.add_argument("target", nargs="?", default=None)

    ex = sub.add_parser("export", help="导出已存消息")
    ex.add_argument("--chat", default=None)
    ex.add_argument("--since", default=None)

    sub.add_parser("stats", help="存储统计")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.load(args.config)
    cfg.behavior.quiet_ui |= args.quiet_ui
    if args.no_activate is not None:
        cfg.behavior.no_activate = args.no_activate
    if args.offscreen is not None:
        cfg.behavior.offscreen = args.offscreen
    if cfg.behavior.quiet_ui and args.cmd not in ('quiet-probe','read','send-text','send-file','recall','stats','export'):
        print('该命令尚不支持静默模式。', file=sys.stderr)
        return 2
    setup_log(cfg.log.level, cfg.log_path)
    log = get_logger("cli")

    if args.cmd == "doctor":
        from .ui.client import WeChatUI

        ui = WeChatUI(cfg, logger=log)
        try:
            ui.attach()
        except WeChatError as exc:
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False, indent=2))
            return 2
        _dump(ui.doctor_report())
        return 0

    svc = Service(cfg, logger=log, dry_run=args.dry_run)
    try:
        if args.cmd == 'quiet-probe':
            from .ui import quiet
            _dump(quiet.probe(svc.ui))
            return 0
        if args.cmd == "sessions":
            items = svc.sessions()
            if args.json:
                _dump([s.as_dict() if hasattr(s, "as_dict") else s.__dict__ for s in items])
            else:
                for s in items:
                    flag = "置顶 " if getattr(s, "pinned", False) else ""
                    unread = f"[{s.unread}] " if getattr(s, "unread", None) else ""
                    print(f"{flag}{unread}{s.name}  {getattr(s, 'preview', '')[:40]}")
            return 0

        if args.cmd == "send-text":
            res = svc.send_text(args.chat, args.text, verify=not args.no_verify, force=args.force)
            _dump(res.__dict__)
            return 0 if res.ok else 1

        if args.cmd == "send-file":
            rep = svc.send_file(args.chat, args.paths, verify=not args.no_verify, force=args.force)
            _dump(rep.as_dict())
            return 0 if rep.ok else 1

        if args.cmd == "read":
            rep = svc.read(args.chat, limit=args.limit, save=not args.no_save)
            _dump(rep.as_dict())
            return 0 if rep.ok else 1

        if args.cmd == "reply":
            chats = args.chats or list(cfg.allow.chats)
            if args.loop:
                reps = svc.reply_loop(chats, interval_s=args.interval, rounds=args.rounds)
                _dump([r.as_dict() for r in reps])
            else:
                _dump([svc.reply_once(c).as_dict() for c in chats])
            return 0

        if args.cmd == "recall":
            res = svc.recall(args.chat, text=args.text, index=args.index, force=args.force)
            _dump(res.as_dict())
            return 0 if res.ok else 1

        if args.cmd == "roster":
            if args.what == "sessions":
                _dump([s.__dict__ for s in svc.sessions()])
            elif args.what == "contacts":
                _dump(svc.contacts().as_dict())
            elif args.what == "members":
                if not args.target:
                    print("members 需要群名参数", file=sys.stderr)
                    return 2
                _dump(svc.members(args.target).as_dict())
            elif args.what == "profile":
                if not args.target:
                    print("profile 需要昵称参数", file=sys.stderr)
                    return 2
                _dump(svc.profile(args.target).as_dict())
            else:
                print("\n".join(svc.roster.raw_dump(max_depth=args.depth)))
            return 0

        if args.cmd == "export":
            path: Path = svc.export(chat=args.chat, since=args.since)
            print(str(path))
            return 0

        if args.cmd == "stats":
            _dump(svc.store.stats())
            return 0
    except WeChatError as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False, indent=2))
        return 2
    finally:
        svc.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
