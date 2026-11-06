import asyncio
import logging

from telebot.async_telebot import AsyncTeleBot

import config
import db
from handlers import (
    common,
    content_plan,
    events_admin,
    image_generation,
    nko_info,
    start,
    text_editor,
    text_generation,
    volunteer,
)
from utils.reminders import reminder_loop

logger = logging.getLogger(__name__)


def register_all_handlers(bot):
    # Команды раньше сценариев: /help и /cancel должны работать
    # даже посреди заполнения формы
    common.register_handlers(bot)
    start.register_handlers(bot)
    nko_info.register_handlers(bot)
    text_generation.register_handlers(bot)
    image_generation.register_handlers(bot)
    text_editor.register_handlers(bot)
    content_plan.register_handlers(bot)
    volunteer.register_handlers(bot)
    events_admin.register_handlers(bot)
    # Последним: общий обработчик непонятных сообщений
    common.register_fallback(bot)


async def run():
    await db.init_db()
    await db.init_sample_data()

    bot = AsyncTeleBot(config.TOKEN)
    register_all_handlers(bot)

    reminders_task = asyncio.create_task(reminder_loop(bot))

    logger.info("Бот запущен и готов к работе")
    try:
        await bot.polling()
    finally:
        reminders_task.cancel()
        await db.close_db()


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if not config.validate_config():
        print("\n⛔ Бот не может быть запущен без корректной конфигурации!")
        print("Заполните файл .env по образцу .env.example и перезапустите бота.\n")
        raise SystemExit(1)

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        logger.info("Бот остановлен вручную")


if __name__ == '__main__':
    main()
