import asyncio
import base64
import json
import sys
import textwrap
import unittest

from luice.channels import whatsapp as wa
from luice.scheduler import Undeliverable
from tests.test_features_jobs import make

PRIVATE = "2348012345678@s.whatsapp.net"


class FakeBridge:
    def __init__(self):
        self.sent, self.typed = [], 0

    async def send(self, chat, text):
        self.sent.append((chat, text))

    async def typing(self, chat):
        self.typed += 1


def ready():
    a, store = make([])
    store.ensure_user(f"whatsapp:{PRIVATE}")
    store.update_session(f"whatsapp:{PRIVATE}", {"mode": "ready"})
    return a, store


class Format(unittest.TestCase):
    def test_bold_becomes_whatsapp_bold(self):
        self.assertEqual(wa.to_whatsapp("**Jobs** for you, **now**"), "*Jobs* for you, *now*")

    def test_other_symbols_are_left_alone(self):
        self.assertEqual(wa.to_whatsapp("a < b & c > d"), "a < b & c > d")

    def test_only_private_chats(self):
        self.assertTrue(wa.is_private(PRIVATE))
        self.assertTrue(wa.is_private("1234@lid"))
        self.assertFalse(wa.is_private("120363@g.us"))
        self.assertFalse(wa.is_private("status@broadcast"))

    def test_long_replies_are_split(self):
        out = wa.pieces(["word " * 3000])
        self.assertGreater(len(out), 1)
        self.assertTrue(all(len(p) <= 4000 for p in out))


class BridgeEnv(unittest.TestCase):
    def test_settings_reach_the_bridge_even_when_not_in_the_environment(self):
        env = wa.bridge_env("/data/wa", "2348078002465", base={"PATH": "/bin"})
        self.assertEqual(env, {"PATH": "/bin", "WHATSAPP_AUTH_DIR": "/data/wa", "WHATSAPP_PAIRING_NUMBER": "2348078002465"})

    def test_no_number_means_none_is_set(self):
        self.assertNotIn("WHATSAPP_PAIRING_NUMBER", wa.bridge_env("/data/wa", "", base={}))

    def test_the_login_folder_setting_wins_over_the_environment(self):
        self.assertEqual(wa.bridge_env("/new", base={"WHATSAPP_AUTH_DIR": "/old"})["WHATSAPP_AUTH_DIR"], "/new")


class Handler(unittest.IsolatedAsyncioTestCase):
    async def test_text_gets_a_reply_through_the_core(self):
        a, _ = ready()
        bridge = FakeBridge()
        await wa.make_handler(a, bridge)({"type": "message", "chat": PRIVATE, "text": "/help"})
        self.assertEqual(bridge.typed, 1)
        self.assertTrue(bridge.sent)
        self.assertTrue(all(chat == PRIVATE for chat, _ in bridge.sent))
        self.assertNotIn("**", "".join(t for _, t in bridge.sent))

    async def test_groups_are_ignored(self):
        a, store = ready()
        bridge = FakeBridge()
        await wa.make_handler(a, bridge)({"type": "message", "chat": "120363@g.us", "text": "/help"})
        self.assertEqual(bridge.sent, [])
        self.assertIsNone(store.session("whatsapp:120363@g.us").get("mode"))

    async def test_junk_events_are_ignored(self):
        a, _ = ready()
        bridge = FakeBridge()
        handle = wa.make_handler(a, bridge)
        for event in ({}, {"type": "message"}, {"type": "message", "chat": 5, "text": "x"},
                      {"type": "message", "chat": PRIVATE, "text": 7}, {"type": "other", "chat": PRIVATE}):
            await handle(event)
        self.assertEqual(bridge.sent, [])

    async def test_oversize_and_broken_files_get_a_plain_answer(self):
        a, _ = ready()
        bridge = FakeBridge()
        handle = wa.make_handler(a, bridge)
        big = base64.b64encode(b"x" * (wa.MAX_BYTES + 1)).decode()
        await handle({"type": "file", "chat": PRIVATE, "name": "cv.pdf", "data": big})
        await handle({"type": "file", "chat": PRIVATE, "name": "cv.pdf", "data": "!!not base64!!"})
        await handle({"type": "file", "chat": PRIVATE, "name": "cv.pdf", "size": wa.MAX_BYTES + 1})
        self.assertEqual([t for _, t in bridge.sent], [wa.TOO_BIG, wa.EMPTY_FILE, wa.TOO_BIG])

    async def test_sender_only_serves_whatsapp(self):
        bridge = FakeBridge()
        sender = wa.make_sender(bridge)
        await sender("telegram", "1", ["hi"])
        await sender("whatsapp", PRIVATE, ["**hi**"])
        self.assertEqual(bridge.sent, [(PRIVATE, "*hi*")])


# A stand-in for the Node program: echoes every message back as a send, answers sends, then reports logged out.
FAKE = textwrap.dedent("""
    import json, sys
    print(json.dumps({"type": "state", "state": "open"}), flush=True)
    for line in sys.stdin:
        m = json.loads(line)
        if m["type"] == "send":
            gone = m["chat"].startswith("gone")
            print(json.dumps({"type": "sent", "id": m["id"], "ok": not gone, "gone": gone}), flush=True)
            if m["text"] == "bye":
                print(json.dumps({"type": "state", "state": "logged_out"}), flush=True)
                sys.exit(0)
""")


class RealProcess(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bridge = wa.Bridge([sys.executable, "-c", FAKE], restart_first=0.05, restart_max=0.1)
        self.bridge.start()
        for _ in range(100):
            if self.bridge.state == "open":
                break
            await asyncio.sleep(0.05)
        self.assertEqual(self.bridge.state, "open")

    async def asyncTearDown(self):
        await self.bridge.stop()

    async def test_send_waits_for_the_answer(self):
        await self.bridge.send(PRIVATE, "hello")

    async def test_a_number_not_on_whatsapp_is_undeliverable(self):
        with self.assertRaises(Undeliverable):
            await self.bridge.send("gone@s.whatsapp.net", "hello")

    async def test_logged_out_is_not_restarted(self):
        await self.bridge.send(PRIVATE, "bye")
        for _ in range(100):
            if self.bridge.logged_out and self.bridge._supervise_done():
                break
            await asyncio.sleep(0.05)
        self.assertTrue(self.bridge.logged_out)
        with self.assertRaises(ConnectionError):
            await self.bridge.send(PRIVATE, "again")


class Dead(unittest.IsolatedAsyncioTestCase):
    async def test_a_missing_program_does_not_crash_and_sends_fail(self):
        bridge = wa.Bridge(["no-such-program-xyz"], restart_first=0.05, restart_max=0.1)
        bridge.start()
        await asyncio.sleep(0.2)
        with self.assertRaises(ConnectionError):
            await bridge.send(PRIVATE, "hi")
        await bridge.stop()


if __name__ == "__main__":
    unittest.main()
