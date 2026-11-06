import functools

from telebot import types

import db
from gigachat_rest_api import gigachat_rest_service
from handlers.start import show_employee_menu
from utils.generation import run_generation
from utils.keyboards import get_text_generation_modes_keyboard
from utils.prompt_rules import TELEGRAM_FORMATTING_RULES
from utils.states import cancel_user_tasks, is_active_state, text_generation_data

POST_STRUCTURE = """\
Структура поста:
1. Первая строка — короткий цепляющий заголовок без точки, до 60 знаков.
2. Один-два абзаца: что происходит, почему это важно, кого касается.
3. Призыв к действию одной строкой.
4. Последняя строка — 2-3 хештега. Каждый хештег пиши слитно, без пробелов \
внутри: #помощьпожилым #добрыедела."""

POST_LENGTH = (
    "Объём — 200-400 знаков. "
    "Пиши только то, что есть в задании: не выдумывай даты, цифры, имена "
    "и результаты. Если данных не хватает, используй общие слова без конкретики."
)


def build_system_prompt(nko_info):
    if not nko_info:
        role = (
            "Ты — SMM-специалист небольшой НКО. Пишешь посты для Telegram-канала "
            "грамотно, живо и по делу, без канцелярита и общих слов."
        )
    else:
        name = nko_info.get('nko_name') or 'НКО'
        description = nko_info.get('nko_description') or ''
        style = nko_info.get('nko_style') or 'разговорный'
        audience = nko_info.get('nko_audience') or 'широкая аудитория'

        role = (
            f'Ты — SMM-специалист организации «{name}». {description}\n'
            f"Стиль общения: {style}. Аудитория: {audience}.\n"
            "Пишешь посты для Telegram-канала: грамотно, живо и по делу, "
            "без канцелярита и общих слов."
        )

    return f"{role}\n\n{TELEGRAM_FORMATTING_RULES}"


def build_free_prompt(idea):
    return f"""\
Преврати идею в готовый пост для Telegram-канала НКО.

Идея:
{idea}

{POST_STRUCTURE}

{POST_LENGTH}

{TELEGRAM_FORMATTING_RULES}"""


def build_structured_prompt(event_data):
    return f"""\
Создай пост-анонс для Telegram-канала НКО о событии.

Название: {event_data['event_name']}
Дата: {event_data['date']}
Место: {event_data['place']}
Для кого: {event_data['participants']}
Детали: {event_data.get('details') or 'не указаны'}

{POST_STRUCTURE}

Обязательно укажи дату, время и место из формы. Не добавляй факты, которых \
нет в данных.

{POST_LENGTH}

{TELEGRAM_FORMATTING_RULES}"""


def build_examples_prompt(examples, topic):
    return f"""\
Изучи примеры постов НКО и напиши новый пост в том же стиле.

Примеры:
{examples}

Тема нового поста: {topic}

Повтори манеру примеров: длину фраз, обращение к читателю, способ подачи. \
Не копируй их текст и не переноси факты из примеров в новый пост.

{POST_STRUCTURE}

{POST_LENGTH}

{TELEGRAM_FORMATTING_RULES}"""


async def launch_generation(bot, chat_id, user_id, nko_info, prompt):
    """Запустить генерацию поста и отправить результат."""
    system_prompt = build_system_prompt(nko_info)

    async def send_result(post):
        await bot.send_message(
            chat_id,
            f"✅ *Готовый пост:*\n\n{post}",
            parse_mode="Markdown",
        )

    await run_generation(
        bot=bot,
        chat_id=chat_id,
        user_id=user_id,
        state=text_generation_data,
        status_text="⏳ Генерирую пост через GigaChat AI...",
        cancel_text="❌ Генерация текста отменена (запущена новая команда).",
        error_prefix="❌ Ошибка при генерации",
        produce=functools.partial(
            gigachat_rest_service.chat, prompt, system_prompt
        ),
        on_result=send_result,
        on_finish=lambda: show_employee_menu(
            bot, chat_id, "Что-нибудь ещё?"
        ),
    )


def register_handlers(bot):

    @bot.message_handler(func=lambda message: message.text == "📝 Генерация текста")
    async def start_text_generation(message):
        user_id = message.from_user.id

        # Отменяем предыдущие задачи пользователя
        cancel_user_tasks(user_id)

        markup = get_text_generation_modes_keyboard()
        await bot.send_message(
            message.chat.id,
            "📝 *Генерация текста для поста*\n\n"
            "Выберите режим генерации:\n\n"
            "• *Свободный текст* - вы вводите идею, я превращаю её в готовый пост\n"
            "• *Структурированная форма* - я задам вопросы о событии (дата, место и т.д.)\n"
            "• *На основе примеров* - вы даёте примеры постов, я создам новый в том же стиле",
            parse_mode="Markdown",
            reply_markup=markup,
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith("text_gen_"))
    async def handle_text_generation_mode(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        user_id = call.from_user.id

        if call.data == "text_gen_free":
            text_generation_data[user_id] = {'mode': 'free'}
            await bot.send_message(
                call.message.chat.id,
                "✍️ Отлично! Опишите вашу идею для поста в свободной форме.\n\n"
                "Например: _\"Хотим рассказать про акцию сбора вещей для бездомных, которая пройдёт в эти выходные\"_",
                parse_mode="Markdown",
            )

        elif call.data == "text_gen_structured":
            text_generation_data[user_id] = {
                'mode': 'structured',
                'step': 'event_name',
            }
            await bot.send_message(
                call.message.chat.id,
                "📋 Отлично! Давайте заполним информацию о событии.\n\n"
                "*Шаг 1/5:* Как называется событие?",
                parse_mode="Markdown",
            )

        elif call.data == "text_gen_examples":
            text_generation_data[user_id] = {
                'mode': 'examples',
                'step': 'get_examples',
            }
            await bot.send_message(
                call.message.chat.id,
                "📚 Отлично! Пришлите мне 1-3 примера ваших готовых постов.\n\n"
                "Можете прислать их одним сообщением или несколькими подряд. "
                "Когда закончите, напишите *ГОТОВО*.",
                parse_mode="Markdown",
            )

    @bot.message_handler(
        func=lambda message: is_active_state(
            message.from_user.id, text_generation_data
        )
    )
    async def process_text_generation(message):
        user_id = message.from_user.id
        chat_id = message.chat.id
        data = text_generation_data[user_id]
        mode = data.get('mode')

        if mode == 'free':
            nko_info = await db.get_nko_info(user_id)
            await launch_generation(
                bot, chat_id, user_id, nko_info, build_free_prompt(message.text)
            )

        elif mode == 'structured':
            step = data.get('step')

            if step == 'event_name':
                data['event_name'] = message.text
                data['step'] = 'date'
                await bot.send_message(
                    chat_id,
                    "*Шаг 2/5:* Когда состоится событие? (дата и время)",
                    parse_mode="Markdown",
                )

            elif step == 'date':
                data['date'] = message.text
                data['step'] = 'place'
                await bot.send_message(
                    chat_id,
                    "*Шаг 3/5:* Где пройдёт событие? (место/адрес)",
                    parse_mode="Markdown",
                )

            elif step == 'place':
                data['place'] = message.text
                data['step'] = 'participants'
                await bot.send_message(
                    chat_id,
                    "*Шаг 4/5:* Кто приглашён? (целевая аудитория)",
                    parse_mode="Markdown",
                )

            elif step == 'participants':
                data['participants'] = message.text
                data['step'] = 'details'
                await bot.send_message(
                    chat_id,
                    "*Шаг 5/5:* Дополнительные детали (необязательно, можно пропустить, написав \"пропустить\")",
                    parse_mode="Markdown",
                )

            elif step == 'details':
                data['details'] = (
                    message.text if message.text.lower() != 'пропустить' else ''
                )
                nko_info = await db.get_nko_info(user_id)
                await launch_generation(
                    bot, chat_id, user_id, nko_info,
                    build_structured_prompt(data),
                )

        elif mode == 'examples':
            if message.text.upper() == 'ГОТОВО':
                examples = data.get('examples', '')

                if not examples:
                    await bot.send_message(
                        chat_id,
                        "❌ Вы не прислали ни одного примера. Попробуйте ещё раз.",
                    )
                    text_generation_data.pop(user_id, None)
                    await show_employee_menu(bot, chat_id)
                    return

                data['step'] = 'get_topic'
                await bot.send_message(
                    chat_id,
                    "Отлично! Теперь укажите тему для нового поста.\n\n"
                    "Например: _\"Новая программа помощи семьям\"_",
                    parse_mode="Markdown",
                )

            elif data.get('step') == 'get_examples':
                data['examples'] = data.get('examples', '') + message.text + '\n\n'
                await bot.send_message(
                    chat_id,
                    "✅ Пример принят! Можете прислать ещё или написать *ГОТОВО*.",
                    parse_mode="Markdown",
                )

            elif data.get('step') == 'get_topic':
                nko_info = await db.get_nko_info(user_id)
                await launch_generation(
                    bot, chat_id, user_id, nko_info,
                    build_examples_prompt(data.get('examples', ''), message.text),
                )
