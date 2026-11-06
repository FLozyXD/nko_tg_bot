import functools

from gigachat_rest_api import gigachat_rest_service
from handlers.start import show_employee_menu
from utils.generation import run_generation
from utils.prompt_rules import TELEGRAM_FORMATTING_RULES
from utils.states import cancel_user_tasks, is_active_state, text_editor_data

MAX_MESSAGE_LENGTH = 4000


def build_prompt(text):
    return f"""\
Отредактируй текст для публикации в Telegram-канале НКО.

Исходный текст:
{text}

Что сделать:
1. Исправь орфографию, пунктуацию и грамматику.
2. Убери канцелярит, повторы и лишние вводные слова.
3. Разбей слишком длинные предложения.
4. Сохрани смысл, факты, имена и цифры — ничего не добавляй от себя.
5. Если текст уже хорош, скажи это прямо, не переписывай ради переписывания.

Ответ строго по трём блокам. Названия блоков выделяй *жирным* ровно как в \
шаблоне:
*Исправленный текст*
Готовый текст без комментариев и пояснений.

*Что исправлено*
• пункт
• пункт

*Советы*
• пункт

Если серьёзных ошибок нет, в блоке «Что исправлено» напиши «• Серьёзных ошибок нет».

{TELEGRAM_FORMATTING_RULES}"""


def register_handlers(bot):

    @bot.message_handler(func=lambda message: message.text == "✏️ Редактор текста")
    async def start_text_editor(message):
        user_id = message.from_user.id

        # Отменяем предыдущие задачи пользователя
        cancel_user_tasks(user_id)

        text_editor_data[user_id] = {'step': 'get_text'}

        await bot.send_message(
            message.chat.id,
            "✏️ *Редактор текста*\n\n"
            "Пришлите текст, который нужно проверить и отредактировать.\n\n"
            "Я проверю:\n"
            "• Орфографию и грамматику\n"
            "• Логику изложения\n"
            "• Читаемость текста\n"
            "• Дам советы по улучшению",
            parse_mode="Markdown",
        )

    @bot.message_handler(
        func=lambda message: is_active_state(message.from_user.id, text_editor_data)
    )
    async def process_text_editor(message):
        user_id = message.from_user.id
        chat_id = message.chat.id

        async def send_result(result):
            if len(result) > MAX_MESSAGE_LENGTH:
                parts = [
                    result[i:i + MAX_MESSAGE_LENGTH]
                    for i in range(0, len(result), MAX_MESSAGE_LENGTH)
                ]
                for index, part in enumerate(parts, start=1):
                    await bot.send_message(
                        chat_id,
                        f"✏️ *Результат редактирования (часть {index}/{len(parts)}):*\n\n{part}",
                        parse_mode="Markdown",
                    )
            else:
                await bot.send_message(
                    chat_id,
                    f"✏️ *Результат редактирования:*\n\n{result}",
                    parse_mode="Markdown",
                )

        await run_generation(
            bot=bot,
            chat_id=chat_id,
            user_id=user_id,
            state=text_editor_data,
            status_text="⏳ Проверяю текст через GigaChat AI...",
            cancel_text="❌ Редактирование текста отменено (запущена новая команда).",
            error_prefix="❌ Ошибка при редактировании",
            produce=functools.partial(
                gigachat_rest_service.chat, build_prompt(message.text), None
            ),
            on_result=send_result,
            on_finish=lambda: show_employee_menu(
                bot, chat_id, "Что-нибудь ещё?"
            ),
        )
