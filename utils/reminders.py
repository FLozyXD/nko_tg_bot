"""Напоминания волонтёрам о мероприятиях за сутки до начала."""

import asyncio
import logging

import db
from utils.formatting import format_event_date

logger = logging.getLogger(__name__)

REMINDER_WINDOW_HOURS = 24
CHECK_INTERVAL_SECONDS = 30 * 60


def build_reminder_text(event):
    return (
        "⏰ *Напоминание о мероприятии*\n\n"
        f"Скоро: *{event['title']}*\n"
        f"📅 {format_event_date(event['event_date'])}\n"
        f"📍 {event['location']}\n\n"
        "Если планы изменились, запись можно отменить в разделе "
        "«Информация по мероприятию»."
    )


async def send_due_reminders(bot):
    """Отправить напоминания по мероприятиям, до которых меньше суток."""
    events = await db.get_events_starting_soon(REMINDER_WINDOW_HOURS)
    sent = 0

    for event in events:
        users = await db.get_users_without_reminder(event['event_id'])
        for user_id in users:
            try:
                await bot.send_message(
                    user_id,
                    build_reminder_text(event),
                    parse_mode="Markdown",
                )
            except Exception:
                logger.exception(
                    "Не удалось отправить напоминание (user_id=%s, event_id=%s)",
                    user_id,
                    event['event_id'],
                )
                continue

            await db.mark_reminder_sent(event['event_id'], user_id)
            sent += 1

    if sent:
        logger.info("Отправлено напоминаний: %s", sent)
    return sent


async def reminder_loop(bot, interval=CHECK_INTERVAL_SECONDS):
    """Фоновый цикл: проверять ближайшие мероприятия каждые полчаса."""
    while True:
        try:
            await send_due_reminders(bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Ошибка в цикле напоминаний")

        await asyncio.sleep(interval)
