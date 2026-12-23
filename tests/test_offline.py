"""离线单测：不依赖微信在跑，只验证配置/指纹/存储/规则匹配。

运行：python -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_auto.config import Config, ReplyCfg, ReplyRule, StoreCfg  # noqa: E402
from wechat_auto.diff import fingerprint  # noqa: E402
from wechat_auto.models import Message, SendResult, Session  # noqa: E402
from wechat_auto.services import Service  # noqa: E402
from wechat_auto.store import Store  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_defaults(self) -> None:
        cfg = Config.load(None, project_dir=ROOT)
        self.assertEqual(cfg.allow.chats, ["文件传输助手"])
        self.assertEqual(cfg.files.mode, "background")
        self.assertTrue(cfg.reply.enabled)
        self.assertEqual(cfg.store.path, "data/wechat_auto.db")

    def test_allow_list(self) -> None:
        cfg = Config.load(None, project_dir=ROOT)
        self.assertTrue(cfg.allowed("文件传输助手"))
        self.assertFalse(cfg.allowed("某个不存在的群"))
        with self.assertRaises(Exception):
            cfg.require_allowed("某个不存在的群")

    def test_example_toml_parses(self) -> None:
        cfg = Config.load(ROOT / "config.example.toml", project_dir=ROOT)
        self.assertEqual(cfg.allow.chats, ["文件传输助手"])
        self.assertEqual(cfg.reply.quiet_hours, [23, 8])
        ids = [r.id for r in cfg.reply.rules]
        self.assertIn("greet", ids)
        self.assertIn("fallback", ids)


class TestDiff(unittest.TestCase):
    def test_fingerprint_stable(self) -> None:
        a = fingerprint("text", "你好")
        b = fingerprint("text", "你好")
        c = fingerprint("text", "你好 ")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 16)

    def test_fingerprint_kind_separates(self) -> None:
        self.assertNotEqual(fingerprint("text", "x"), fingerprint("file", "x"))


class TestStore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "t.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_sessions_and_messages(self) -> None:
        self.store.save_sessions([Session(name="文件传输助手", aid="a1", rect=(0, 0, 10, 10))])
        self.assertIn("文件传输助手", self.store.known_chats())
        n = self.store.add_messages(
            [
                Message(chat="文件传输助手", kind="text", text="hi", fp="f1", ts="2026-12-22T10:00:00"),
                Message(chat="文件传输助手", kind="text", text="yo", fp="f2", ts="2026-12-22T10:00:01"),
            ]
        )
        self.assertEqual(n, 2)
        # add_messages 不做去重（去重由上层 diff_window/is_recent_echo 负责），只验证批量写入条数
        self.assertEqual(self.store.add_messages([Message(chat="文件传输助手", kind="text", text="hi", fp="f1")]), 1)
        self.assertEqual(len(self.store.recent_messages("文件传输助手")), 3)

    def test_send_and_stats(self) -> None:
        self.store.add_send(SendResult(ok=True, chat="文件传输助手", kind="text", payload="x", method="background"))
        st = self.store.stats()
        self.assertGreaterEqual(st.get("sends", 0), 1)


class TestReplyRules(unittest.TestCase):
    def _cfg(self, rules: list[ReplyRule], quiet: list[int] | None = None) -> Config:
        cfg = Config.load(None, project_dir=ROOT)
        cfg.reply = ReplyCfg(enabled=True, rules=rules, quiet_hours=quiet or [])
        return cfg

    def test_keyword_and_priority(self) -> None:
        svc = Service(self._cfg([
            ReplyRule(id="low", match="always", reply="a", priority=-10),
            ReplyRule(id="hi", match="keyword", keywords=["你好"], reply="b", priority=10),
        ]))
        rule = svc._match_rule(Message(kind="text", text="你好呀"))
        self.assertIsNotNone(rule)
        self.assertEqual(rule.id, "hi")
        fallback = svc._match_rule(Message(kind="text", text="随便说说"))
        self.assertEqual(fallback.id, "low")

    def test_regex(self) -> None:
        svc = Service(self._cfg([ReplyRule(id="p", match="regex", regex=r"^ping\b", reply="pong")]))
        self.assertEqual(svc._match_rule(Message(kind="text", text="ping 一下")).id, "p")
        self.assertIsNone(svc._match_rule(Message(kind="text", text="a ping")))

    def test_prefix(self) -> None:
        svc = Service(self._cfg([ReplyRule(id="k", match="prefix", keywords=["【工单】"], reply="ok")]))
        self.assertEqual(svc._match_rule(Message(kind="text", text="【工单】漏水")).id, "k")
        self.assertIsNone(svc._match_rule(Message(kind="text", text="漏水【工单】")))

    def test_quiet_hours(self) -> None:
        svc = Service(self._cfg([], quiet=[23, 8]))
        self.assertTrue(svc._in_quiet_hours(datetime(2026, 12, 22, 23, 30)))
        self.assertTrue(svc._in_quiet_hours(datetime(2026, 12, 22, 7, 59)))
        self.assertFalse(svc._in_quiet_hours(datetime(2026, 12, 22, 12, 0)))

    def test_quiet_hours_wraps_within_day(self) -> None:
        svc = Service(self._cfg([], quiet=[13, 14]))
        self.assertTrue(svc._in_quiet_hours(datetime(2026, 12, 22, 13, 30)))
        self.assertFalse(svc._in_quiet_hours(datetime(2026, 12, 22, 14, 30)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
