"""Telegram: the thin layer between a chat app and `Lucie.handle`."""
from __future__ import annotations

import logging
from typing import Any

from telegram import ReplyKeyboardMarkup, Update
from telegram.constants import ChatAction, ChatType, ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from .. import commands, texts
from ..core import Lucie
from ..cv import MAX_BYTES
from ..scheduler import Undeliverable
from .format import split, to_html

log = logging.getLogger(__name__)
CHANNEL = "telegram"
KEYBOARD = ReplyKeyboardMarkup(commands.BUTTON_ROWS, resize_keyboard=True)


async def send(bot_message: Any, replies: list[str]) -> None:
    """Send replies in order. If Telegram rejects the formatting, send that piece as plain text."""
    pieces = [(to_html(plain), plain) for reply in replies for plain in split(reply)]
    for i, (html_text, plain) in enumerate(pieces):
        markup = KEYBOARD if i == len(pieces) - 1 else None
        try:
            await bot_message.reply_text(html_text, parse_mode=ParseMode.HTML, reply_markup=markup,
                                         disable_web_page_preview=True)
        except BadRequest:
            await bot_message.reply_text(plain, reply_markup=markup, disable_web_page_preview=True)


def _private(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat and chat.type == ChatType.PRIVATE and update.effective_message)


def make_handlers(app: Lucie):
    async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not _private(update):
            return
        message = update.effective_message
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        await send(message, await app.handle(CHANNEL, str(update.effective_chat.id), message.text or ""))

    async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not _private(update):
            return
        message, doc = update.effective_message, update.effective_message.document
        chat_id = str(update.effective_chat.id)
        if doc.file_size and doc.file_size > MAX_BYTES:  # decided before anything is downloaded
            await send(message, ["That file is too big (over 10 MB). Send a smaller PDF or paste the text here."])
            return
        await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        try:
            data = bytes(await (await doc.get_file()).download_as_bytearray())
        except TelegramError:
            await send(message, ["I couldn't download that file. Please try sending it again."])
            return
        await send(message, await app.handle_file(CHANNEL, chat_id, doc.file_name or "cv", data))

    async def on_other(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if _private(update):
            await send(update.effective_message, [texts.EMPTY])

    async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        # Only the kind of error: the text of a network error can contain the bot's token.
        log.error("telegram handler failed: %s", type(context.error).__name__)

    return on_text, on_document, on_other, on_error


# The list Telegram shows when someone types "/" or taps the menu button. Each one is understood by commands.parse.
MENU = [
    ("start", "Say hi and set up your profile"),
    ("find", "Find jobs that match you"),
    ("last", "Show the last list of jobs again"),
    ("startups", "Startups that just announced funding, picked for you"),
    ("skills", "Skills to learn to keep up in your field"),
    ("cvtips", "How to make your CV stronger"),
    ("profile", "See what Lucie knows about you"),
    ("proposal", "Write a proposal for a job, e.g. /proposal 1"),
    ("email", "Write a cold email, e.g. /email 1"),
    ("portfolio", "Write a portfolio blurb"),
    ("practice", "Practise an interview or client call"),
    ("daily", "Get matches every day, e.g. /daily 08:00"),
    ("applied", "Mark jobs you applied to"),
    ("timezone", "Set your time zone"),
    ("privacy", "See what Lucie keeps"),
    ("help", "See everything Lucie can do"),
    ("reset", "Delete everything Lucie knows about you"),
]


async def publish_menu(application: Application) -> None:
    """Tell Telegram about the commands. A failure here must not stop the bot."""
    try:
        await application.bot.set_my_commands(MENU)
    except TelegramError as e:
        log.warning("could not publish the command menu: %s", type(e).__name__)


def build(app: Lucie, token: str) -> Application:
    on_text, on_document, on_other, on_error = make_handlers(app)
    application = Application.builder().token(token).concurrent_updates(True).build()
    application.add_handler(MessageHandler(filters.TEXT, on_text))
    application.add_handler(MessageHandler(filters.Document.ALL, on_document))
    application.add_handler(MessageHandler(filters.ALL & ~filters.StatusUpdate.ALL, on_other))
    application.add_error_handler(on_error)
    return application


def make_sender(bot: Any):
    """What the scheduler uses to message someone first. A person who blocked the bot is reported as unreachable."""
    async def sender(channel: str, chat_id: str, replies: list[str]) -> None:
        if channel != CHANNEL:
            return
        pieces = [(to_html(plain), plain) for reply in replies for plain in split(reply)]
        for i, (html_text, plain) in enumerate(pieces):
            markup = KEYBOARD if i == len(pieces) - 1 else None
            try:
                try:
                    await bot.send_message(int(chat_id), html_text, parse_mode=ParseMode.HTML, reply_markup=markup,
                                           disable_web_page_preview=True)
                except BadRequest:
                    await bot.send_message(int(chat_id), plain, reply_markup=markup, disable_web_page_preview=True)
            except Forbidden:
                raise Undeliverable() from None
    return sender
