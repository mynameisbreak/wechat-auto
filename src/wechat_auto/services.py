"""服务层：把 UI 动作 + 配置 + 存储编排成 4 个可复用能力。

- send_text / send_file：发送（可 dry-run）
- read：读取消息并落库
- reply_once / reply_loop：按规则自动回复
- recall：撤回自己发的最后一条（或指定文本）
"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from . import selectors as S
from .config import Config, ReplyRule
from .diff import fingerprint
from .errors import ChatNotFoundError, SendError
from .logutil import get as get_logger
from .models import Message, SendResult
from .store import Store
from .ui.client import WeChatUI
from .ui.files import FileReport, FileSender
from .ui.recall import RecallResult, Recaller
from .ui.roster import Roster, RosterReport


@dataclass
class ReplyReport:
    ok: bool = True
    chat: str = ""
    trigger: str = ""
    text: str = ""
    rule_id: str = ""
    detail: str = ""
    dry_run: bool = False
    skipped: str = ""
    send: SendResult | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "chat": self.chat,
            "trigger": self.trigger,
            "text": self.text,
            "rule_id": self.rule_id,
            "detail": self.detail,
            "dry_run": self.dry_run,
            "skipped": self.skipped,
            "send": asdict(self.send) if self.send else None,
        }


@dataclass
class ReadReport:
    ok: bool = True
    chat: str = ""
    messages: list[Message] = field(default_factory=list)
    saved: int = 0
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "chat": self.chat,
            "count": len(self.messages),
            "saved": self.saved,
            "messages": [
                {
                    "kind": m.kind,
                    "text": m.text,
                    "ts": m.ts,
                    "fp": m.fp,
                    "direction": m.direction,
                    "raw": m.raw,
                }
                for m in self.messages
            ],
            "detail": self.detail,
        }


class Service:
    def __init__(
        self,
        cfg: Config | None = None,
        *,
        logger: Any | None = None,
        dry_run: bool = False,
    ) -> None:
        self.cfg = cfg or Config.load()
        self.log = logger or get_logger("service")
        self.dry_run = dry_run
        self._ui: WeChatUI | None = None
        self._store: Store | None = None
        self._sender: FileSender | None = None
        self._recaller: Recaller | None = None
        self._roster: Roster | None = None

    # ------------------------------------------------------------- 组件装配
    @property
    def ui(self) -> WeChatUI:
        if self._ui is None:
            self._ui = WeChatUI(self.cfg, logger=self.log, dry_run=self.dry_run)
        return self._ui

    @property
    def store(self) -> Store:
        if self._store is None:
            self._store = Store(self.cfg.db_path)
        return self._store

    @property
    def sender(self) -> FileSender:
        if self._sender is None:
            self._sender = FileSender(self.ui, self.cfg, logger=self.log)
        return self._sender

    @property
    def recaller(self) -> Recaller:
        if self._recaller is None:
            self._recaller = Recaller(self.ui, self.cfg, logger=self.log)
        return self._recaller

    @property
    def roster(self) -> Roster:
        if self._roster is None:
            self._roster = Roster(self.ui, self.cfg, logger=self.log)
        return self._roster

    # ---------------------------------------------------------------- 发文字
    def send_text(self, chat: str, text: str, **kw: Any) -> SendResult:
        res = self.ui.send_text(chat, text, **kw)
        if self.dry_run:
            return res
        try:
            self.store.add_send(res)
        except Exception as exc:  # noqa: BLE001 - 落库失败不影响发送结果
            self.log.warning("发送记录落库失败：%s", exc)
        return res

    # ---------------------------------------------------------------- 发文件
    def send_file(self, chat: str, paths: Iterable[str], **kw: Any) -> FileReport:
        rep = self.sender.send(chat, list(paths), **kw)
        self.log.info("发文件 %s → %s ok=%s detail=%s", len(rep.files), chat, rep.ok, rep.detail)
        return rep

    # ------------------------------------------------------------------ 读信
    def read(self, chat: str, *, limit: int = 50, save: bool = True) -> ReadReport:
        self.cfg.require_allowed(chat)
        self.ui.ensure_chat(chat)
        self.ui.snapshot_focus()
        items = self.ui.read_items()
        tail = items[-limit:] if limit > 0 else items
        rep = ReadReport(chat=chat, messages=tail)
        if save and not self.dry_run:
            try:
                rep.saved = self.store.add_messages(tail)
            except Exception as exc:  # noqa: BLE001
                self.log.warning("消息落库失败：%s", exc)
                rep.detail = f"落库失败：{exc}"
        return rep

    # -------------------------------------------------------------- 自动回复
    def _match_rule(self, msg: Message) -> ReplyRule | None:
        text = msg.text or ""
        best: tuple[int, ReplyRule] | None = None
        for rule in sorted(self.cfg.reply.rules, key=lambda r: -r.priority):
            hit = False
            if rule.match == "always":
                hit = bool(text.strip())
            elif rule.match == "keyword":
                hit = any(k and k in text for k in rule.keywords)
            elif rule.match == "prefix":
                hit = any(k and text.strip().startswith(k) for k in rule.keywords)
            elif rule.match == "regex":
                try:
                    hit = bool(re.search(rule.regex, text))
                except re.error:
                    hit = False
            if hit and (best is None or rule.priority > best[0]):
                best = (rule.priority, rule)
        return best[1] if best else None

    def _in_quiet_hours(self, now: datetime | None = None) -> bool:
        hours = self.cfg.reply.quiet_hours
        if len(hours) != 2:
            return False
        now = now or datetime.now()
        start, end = int(hours[0]) % 24, int(hours[1]) % 24
        h = now.hour
        return (start <= h < end) if start <= end else (h >= start or h < end)

    def reply_once(self, chat: str, *, force: bool = False) -> ReplyReport:
        """检查最后一条对方消息，命中规则则回复。"""
        if not self.cfg.reply.enabled and not force:
            return ReplyReport(ok=True, chat=chat, skipped="自动回复已关闭（reply.enabled=false）")
        if self._in_quiet_hours() and not force:
            return ReplyReport(ok=True, chat=chat, skipped="处于免打扰时段")
        self.cfg.require_allowed(chat)
        self.ui.ensure_chat(chat)
        items = self.ui.read_items()
        if not items:
            return ReplyReport(ok=True, chat=chat, skipped="消息列表为空")
        last = items[-1]
        if last.kind in ("time", "system") or last.direction is True:
            return ReplyReport(ok=True, chat=chat, skipped="最后一条不是对方发来的消息")
        if not last.text.strip():
            return ReplyReport(ok=True, chat=chat, skipped="最后一条无可回复文本")
        if self.store.is_recent_echo(chat, last.text, within_s=300):
            return ReplyReport(ok=True, chat=chat, skipped="该消息已回复过（去重）")
        rule = self._match_rule(last)
        if rule is None:
            return ReplyReport(ok=True, chat=chat, trigger=last.text[:80], skipped="没有规则命中")
        if not rule.reply.strip():
            return ReplyReport(ok=False, chat=chat, trigger=last.text[:80], rule_id=rule.id, detail="规则回复内容为空")
        # 冷却 / 日上限
        last_ts = self.store.last_reply_ts(chat)
        cooldown = rule.cooldown_s if rule.cooldown_s is not None else self.cfg.reply.cooldown_s
        if last_ts and cooldown:
            try:
                last_epoch = datetime.fromisoformat(str(last_ts)).timestamp()
            except ValueError:
                last_epoch = 0.0
            if last_epoch and (time.time() - last_epoch) < cooldown:
                return ReplyReport(
                    ok=True, chat=chat, trigger=last.text[:80], rule_id=rule.id,
                    skipped=f"冷却中（{int(cooldown - (time.time() - last_epoch))}s）",
                )
        today = self.store.replies_today(chat)
        if today >= self.cfg.reply.max_per_chat_per_day:
            return ReplyReport(ok=True, chat=chat, rule_id=rule.id, skipped=f"今日已回复 {today} 条，达到上限")

        rep = ReplyReport(ok=True, chat=chat, trigger=last.text[:80], text=rule.reply, rule_id=rule.id, dry_run=self.dry_run)
        if self.dry_run:
            rep.detail = "dry-run：未真正发送"
            return rep
        try:
            res = self.ui.send_text(chat, rule.reply)
            rep.send = res
            rep.detail = res.detail
            self.store.add_send(res)
            self.store.add_reply(chat, last.fp or fingerprint(last.kind, last.text), rule.id, rule.reply, True, res.detail)
        except Exception as exc:  # noqa: BLE001
            rep.ok = False
            rep.detail = f"{type(exc).__name__}: {exc}"
            self.store.add_reply(chat, last.fp or fingerprint(last.kind, last.text), rule.id, rule.reply, False, rep.detail)
        return rep

    def reply_loop(self, chats: list[str], *, interval_s: float | None = None, rounds: int | None = None) -> list[ReplyReport]:
        interval = self.cfg.reply.interval_s if interval_s is None else interval_s
        out: list[ReplyReport] = []
        n = 0
        while rounds is None or n < rounds:
            n += 1
            for chat in chats:
                try:
                    rep = self.reply_once(chat)
                except ChatNotFoundError as exc:
                    self.log.warning("跳过会话 %s：%s", chat, exc)
                    continue
                except Exception as exc:  # noqa: BLE001
                    self.log.warning("会话 %s 回复异常：%s", chat, exc)
                    continue
                if not rep.skipped:
                    out.append(rep)
                    self.log.info("已回复 %s（规则 %s）", chat, rep.rule_id)
            if rounds is not None and n >= rounds:
                break
            time.sleep(max(0.5, interval))
        return out

    # ------------------------------------------------------------------ 撤回
    def recall(self, chat: str, *, text: str | None = None, index: int | None = None, verify: bool = True, force: bool = False) -> RecallResult:
        res = self.recaller.recall(chat, text=text, index=index, verify=verify, force=force)
        if self.dry_run:
            return res
        try:
            from .models import RecallResult as StoredRecall

            self.store.add_recall(
                StoredRecall(
                    ok=res.ok,
                    chat=res.chat,
                    target=res.text,
                    method=res.method,
                    detail=res.detail,
                    elapsed_ms=res.elapsed_ms,
                )
            )
        except Exception as exc:  # noqa: BLE001
            self.log.warning("撤回记录落库失败：%s", exc)
        return res

    # ------------------------------------------------------------------ 名录
    def sessions(self) -> list[Any]:
        out = self.roster.sessions()
        if not self.dry_run:
            try:
                self.store.save_sessions(out)
            except Exception as exc:  # noqa: BLE001
                self.log.warning("会话落库失败：%s", exc)
        return out

    def contacts(self) -> RosterReport:
        return self.roster.contacts()

    def members(self, group: str) -> RosterReport:
        return self.roster.members(group)

    def profile(self, name: str) -> RosterReport:
        return self.roster.profile(name)

    # ------------------------------------------------------------------ 导出
    def export(self, *, chat: str | None = None, since: str | None = None) -> Path:
        data = list(self.store.export_messages(chat=chat, since=since))
        out_dir = self.cfg.resolve("data/export")
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"messages-{chat or 'all'}-{stamp}.json".replace("/", "_").replace("\\", "_")
        path = out_dir / name
        path.write_text(__import__("json").dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def close(self) -> None:
        if self._ui is not None:
            try:
                self._ui.release()
            except Exception as exc:  # noqa: BLE001 - 收尾失败不该盖住主流程结果
                self.log.debug("释放微信窗口失败：%s", exc)
            self._ui = None
        if self._store is not None:
            self._store.close()
            self._store = None
