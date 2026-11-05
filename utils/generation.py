"""Общий раннер асинхронной генерации через LLM.

Все сценарии (текст, картинка, редактор, контент-план) выполняют одну и ту же
последовательность: показать статус, вызвать синхронный клиент LLM в отдельном
потоке, отправить результат, обработать отмену и ошибку, очистить состояние.
"""

import asyncio
import logging

from utils.states import active_tasks

logger = logging.getLogger(__name__)


async def _delete_message(bot, chat_id, message_id):
    """Удалить сообщение, не падая, если его уже нет."""
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        logger.debug(
            "Не удалось удалить сообщение %s в чате %s", message_id, chat_id
        )


async def run_generation(
    *,
    bot,
    chat_id,
    user_id,
    state,
    status_text,
    cancel_text,
    error_prefix,
    produce,
    on_result,
    on_finish=None,
):
    """Запустить генерацию в фоне и корректно её завершить.

    produce   - синхронная функция без аргументов, возвращает результат LLM;
    on_result - корутина, получающая результат и отправляющая его пользователю;
    on_finish - необязательная корутина, вызываемая после завершения.
    """
    status_msg = await bot.send_message(chat_id, status_text)

    async def worker():
        try:
            result = await asyncio.to_thread(produce)
            await _delete_message(bot, chat_id, status_msg.message_id)
            await on_result(result)
        except asyncio.CancelledError:
            await _delete_message(bot, chat_id, status_msg.message_id)
            await bot.send_message(chat_id, cancel_text)
            raise
        except Exception as exc:
            logger.exception("Ошибка генерации (user_id=%s)", user_id)
            await _delete_message(bot, chat_id, status_msg.message_id)
            await bot.send_message(chat_id, f"{error_prefix}: {exc}")
        finally:
            state.pop(user_id, None)
            if active_tasks.get(user_id) is asyncio.current_task():
                active_tasks.pop(user_id, None)
            if on_finish is not None:
                await on_finish()

    task = asyncio.create_task(worker())
    active_tasks[user_id] = task
    return task
