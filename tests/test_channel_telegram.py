import unittest
from types import SimpleNamespace

from telegram.constants import ChatType
from telegram.error import BadRequest

from luice.channels import telegram as tg
from tests.test_features_jobs import make


class Msg:
    def __init__(self, text="", document=None, fail_html=False):
        self.text, self.document, self.sent, self.fail_html = text, document, [], fail_html

    async def reply_text(self, text, parse_mode=None, reply_markup=None, disable_web_page_preview=None):
        if parse_mode and self.fail_html:
            raise BadRequest("can't parse entities")
        self.sent.append((text, parse_mode, reply_markup))


class Bot:
    def __init__(self):
        self.actions = []

    async def send_chat_action(self, chat_id, action):
        self.actions.append(action)


def ready(*args):
    a, store = make(*args)
    store.ensure_user("telegram:1")
    store.update_session("telegram:1", {"mode": "ready"})
    return a, store


def update(msg, chat_type=ChatType.PRIVATE):
    return SimpleNamespace(effective_chat=SimpleNamespace(id=1, type=chat_type), effective_message=msg)


def ctx():
    return SimpleNamespace(bot=Bot(), error=None)


class TelegramTest(unittest.IsolatedAsyncioTestCase):
    async def test_text_goes_to_luice_and_replies_come_back_formatted(self):
        a, _ = ready([])
        on_text, *_ = tg.make_handlers(a)
        msg = Msg("help")
        await on_text(update(msg), ctx())
        self.assertIn("<b>Jobs</b>", msg.sent[-1][0])
        self.assertEqual(msg.sent[-1][1], "HTML")
        self.assertIsNotNone(msg.sent[-1][2])         # the keyboard rides on the last message
        self.assertTrue(all(s[2] is None for s in msg.sent[:-1]))

    async def test_groups_are_ignored(self):
        a, store = make([])
        on_text, *_ = tg.make_handlers(a)
        msg = Msg("help")
        await on_text(update(msg, ChatType.GROUP), ctx())
        self.assertEqual(msg.sent, [])

    async def test_falls_back_to_plain_text_when_formatting_is_refused(self):
        a, _ = ready([])
        on_text, *_ = tg.make_handlers(a)
        msg = Msg("help", fail_html=True)
        await on_text(update(msg), ctx())
        self.assertTrue(msg.sent)
        self.assertIsNone(msg.sent[0][1])
        self.assertIn("**Jobs**", msg.sent[0][0])

    async def test_oversized_document_is_refused_before_download(self):
        a, _ = make([])
        _, on_document, *_ = tg.make_handlers(a)

        class Doc:
            file_size, file_name = 50 * 1024 * 1024, "cv.pdf"

            async def get_file(self):
                raise AssertionError("must not download")

        msg = Msg(document=Doc())
        await on_document(update(msg), ctx())
        self.assertIn("too big", msg.sent[0][0])

    async def test_document_is_passed_on_as_bytes(self):
        a, _ = make([])
        _, on_document, *_ = tg.make_handlers(a)

        class File:
            async def download_as_bytearray(self):
                return bytearray(b"\x89PNG....")

        class Doc:
            file_size, file_name = 100, "pic.png"

            async def get_file(self):
                return File()

        msg = Msg(document=Doc())
        await on_document(update(msg), ctx())
        self.assertIn("PDF and Word", msg.sent[0][0])

    async def test_photos_and_stickers_get_a_hint(self):
        a, _ = make([])
        _, _, on_other, _ = tg.make_handlers(a)
        msg = Msg()
        await on_other(update(msg), ctx())
        self.assertIn("only read text", msg.sent[0][0])

    async def test_error_handler_logs_only_the_type(self):
        a, _ = make([])
        *_, on_error = tg.make_handlers(a)
        c = ctx()
        c.error = RuntimeError("https://api.telegram.org/bot123:SECRET/getUpdates failed")
        with self.assertLogs("luice.channels.telegram", "ERROR") as logs:
            await on_error(None, c)
        self.assertNotIn("SECRET", "\n".join(logs.output))

    def test_application_builds_with_concurrent_updates(self):
        a, _ = make([])
        application = tg.build(a, "123456:ABC-DEF")
        self.assertTrue(application.concurrent_updates)


class SenderTest(unittest.IsolatedAsyncioTestCase):
    async def test_sender_sends_and_reports_blocked_users(self):
        from telegram.error import Forbidden
        from luice.scheduler import Undeliverable

        class FakeBot:
            def __init__(self, fail=None):
                self.sent, self.fail = [], fail

            async def send_message(self, chat_id, text, **kw):
                if self.fail:
                    raise self.fail
                self.sent.append((chat_id, text, kw.get("parse_mode")))

        bot = FakeBot()
        await tg.make_sender(bot)("telegram", "42", ["**Hi** there"])
        self.assertEqual(bot.sent, [(42, "<b>Hi</b> there", "HTML")])
        await tg.make_sender(bot)("whatsapp", "42", ["ignored"])
        self.assertEqual(len(bot.sent), 1)
        with self.assertRaises(Undeliverable):
            await tg.make_sender(FakeBot(Forbidden("blocked")))("telegram", "42", ["x"])


class MenuTests(unittest.IsolatedAsyncioTestCase):
    def test_every_menu_entry_is_a_command_lucie_understands(self):
        from luice import commands
        from luice.channels.telegram import MENU
        for name, description in MENU:
            self.assertTrue(commands.parse("/" + name), name)
            self.assertTrue(0 < len(description) <= 256)
            self.assertRegex(name, r"^[a-z0-9_]{1,32}$")

    async def test_publishing_the_menu_sends_it_and_survives_errors(self):
        from telegram.error import NetworkError
        from luice.channels import telegram as tg

        class Bot:
            def __init__(self, fail=False): self.sent, self.fail = None, fail
            async def set_my_commands(self, commands):
                if self.fail: raise NetworkError("down")
                self.sent = commands

        class App:
            def __init__(self, bot): self.bot = bot

        ok = Bot()
        await tg.publish_menu(App(ok))
        self.assertEqual(ok.sent, tg.MENU)
        await tg.publish_menu(App(Bot(fail=True)))   # no exception
