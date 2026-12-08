"""Telegram control bot for creating, reviewing and optionally publishing drafts.

The bot does not generate AI text yet. Publishing is disabled unless explicitly enabled
in the local environment, and only the configured admin user may control it.
"""
from __future__ import annotations

import logging
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from app.config import get_settings
from app.database import Database
from app.statuses import DraftStatus, InvalidStatusTransition

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()
database = Database(settings.database_path)
database.initialize()
ADMIN_TELEGRAM_USER_ID = os.getenv("ADMIN_TELEGRAM_USER_ID", "").strip()
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def is_admin(update: Update) -> bool:
    user = update.effective_user
    return bool(user and ADMIN_TELEGRAM_USER_ID and str(user.id) == ADMIN_TELEGRAM_USER_ID)


async def require_admin(update: Update) -> bool:
    if is_admin(update):
        return True
    if update.effective_message:
        await update.effective_message.reply_text(
            "Доступ закрыт. Добавь свой Telegram ID в ADMIN_TELEGRAM_USER_ID в локальном .env."
        )
    return False


def draft_text(draft_id: int) -> str:
    draft = database.get_draft(draft_id)
    versions = database.get_versions(draft_id)
    if not draft or not versions:
        raise ValueError(f"Черновик #{draft_id} не найден")
    body = versions[-1]["body"]
    return f"{draft['title']}\n\n{body}\n\nСтатус: {draft['status']} · ID: {draft_id}"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_admin(update):
        return
    await update.effective_message.reply_text(
        "Квадропасека Content Bot на связи.\n\n"
        "Команды:\n"
        "/draft Заголовок | текст — создать черновик\n"
        "/status ID — посмотреть черновик\n"
        "/help — помощь\n\n"
        "Бот пока не генерирует тексты через ИИ. Публикация выключена по умолчанию."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)


async def create_draft(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_admin(update):
        return
    raw = " ".join(context.args).strip()
    if "|" not in raw:
        await update.effective_message.reply_text(
            "Формат команды:\n/draft Заголовок поста | Полный текст публикации"
        )
        return
    title, body = (part.strip() for part in raw.split("|", 1))
    if not title or not body:
        await update.effective_message.reply_text("Нужны и заголовок, и текст поста.")
        return
    package_id = database.create_package(title=f"Черновик: {title}", channel="telegram")
    draft_id = database.create_draft(package_id, title, body, created_by=str(update.effective_user.id))
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Отправить на согласование", callback_data=f"review:{draft_id}")]])
    await update.effective_message.reply_text(draft_text(draft_id), reply_markup=keyboard)


async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_admin(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.effective_message.reply_text("Формат: /status ID")
        return
    draft_id = int(context.args[0])
    draft = database.get_draft(draft_id)
    if not draft:
        await update.effective_message.reply_text("Такого черновика нет.")
        return
    keyboard = None
    if draft["status"] == DraftStatus.DRAFT.value:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("На согласование", callback_data=f"review:{draft_id}")]])
    elif draft["status"] == DraftStatus.IN_REVIEW.value:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Одобрить", callback_data=f"approve:{draft_id}"), InlineKeyboardButton("Отклонить", callback_data=f"reject:{draft_id}")]])
    elif draft["status"] == DraftStatus.APPROVED.value and settings.publishing_enabled and TELEGRAM_CHANNEL_ID:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Опубликовать в канал", callback_data=f"publish:{draft_id}")]])
    await update.effective_message.reply_text(draft_text(draft_id), reply_markup=keyboard)


async def handle_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    if not is_admin(update):
        await query.answer("Нет доступа", show_alert=True)
        return
    await query.answer()
    try:
        action, raw_id = (query.data or "").split(":", 1)
        draft_id = int(raw_id)
        draft = database.get_draft(draft_id)
        if not draft:
            await query.edit_message_text("Черновик не найден.")
            return

        if action == "review":
            database.record_transition(draft_id, draft["status"], DraftStatus.IN_REVIEW.value, actor=str(update.effective_user.id))
        elif action == "approve":
            database.record_transition(draft_id, draft["status"], DraftStatus.APPROVED.value, actor=str(update.effective_user.id))
        elif action == "reject":
            database.record_transition(draft_id, draft["status"], DraftStatus.REJECTED.value, actor=str(update.effective_user.id))
        elif action == "publish":
            if not settings.publishing_enabled:
                await query.edit_message_text("Публикация отключена. Установи PUBLISHING_ENABLED=true в .env только после проверки.")
                return
            if not TELEGRAM_CHANNEL_ID:
                await query.edit_message_text("Не задан TELEGRAM_CHANNEL_ID в локальном .env.")
                return
            if draft["status"] != DraftStatus.APPROVED.value:
                await query.edit_message_text("Можно публиковать только одобренный черновик.")
                return
            versions = database.get_versions(draft_id)
            if not versions:
                await query.edit_message_text("У черновика нет текста.")
                return
            await context.bot.send_message(
                chat_id=TELEGRAM_CHANNEL_ID,
                text=f"{draft['title']}\n\n{versions[-1]['body']}",
            )
            database.record_transition(draft_id, draft["status"], DraftStatus.PUBLISHED.value, actor=str(update.effective_user.id), comment="Published to configured Telegram channel")
        else:
            await query.edit_message_text("Неизвестное действие.")
            return
        updated = database.get_draft(draft_id)
        message = draft_text(draft_id)
        keyboard = None
        if updated and updated["status"] == DraftStatus.IN_REVIEW.value:
            keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Одобрить", callback_data=f"approve:{draft_id}"), InlineKeyboardButton("Отклонить", callback_data=f"reject:{draft_id}")]])
        elif updated and updated["status"] == DraftStatus.APPROVED.value and settings.publishing_enabled and TELEGRAM_CHANNEL_ID:
            keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Опубликовать в канал", callback_data=f"publish:{draft_id}")]])
        await query.edit_message_text(message, reply_markup=keyboard)
    except InvalidStatusTransition as exc:
        await query.edit_message_text(f"Такой переход статуса запрещён: {exc}")
    except (ValueError, TypeError) as exc:
        logger.exception("Invalid bot action")
        await query.edit_message_text(f"Не удалось выполнить действие: {exc}")
    except Exception:
        logger.exception("Telegram bot action failed")
        await query.edit_message_text("Произошла ошибка. Проверь журнал приложения и настройки.")


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("Не задан TELEGRAM_BOT_TOKEN. Скопируй .env.example в .env и добавь токен локально.")
    if not ADMIN_TELEGRAM_USER_ID:
        raise SystemExit("Не задан ADMIN_TELEGRAM_USER_ID в локальном .env.")
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("draft", create_draft))
    application.add_handler(CommandHandler("status", show_status))
    application.add_handler(CallbackQueryHandler(handle_action))
    logger.info("Telegram bot is starting; publishing_enabled=%s", settings.publishing_enabled)
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
