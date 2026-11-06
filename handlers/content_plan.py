import functools
from datetime import date

from telebot import types

import db
from gigachat_rest_api import gigachat_rest_service
from handlers.start import show_employee_menu
from utils.generation import run_generation
from utils.keyboards import (
    get_content_plan_frequency_keyboard,
    get_content_plan_period_keyboard,
)
from utils.prompt_rules import TELEGRAM_FORMATTING_RULES
from utils.states import cancel_user_tasks, content_plan_data

FREQUENCY_MAP = {
    "cp_freq_1pw": "1 раз в неделю",
    "cp_freq_2pw": "2 раза в неделю",
    "cp_freq_3pw": "3 раза в неделю",
    "cp_freq_2-3pw": "2-3 раза в неделю",
    "cp_freq_daily": "ежедневно",
}

# Сколько постов в неделю требовать от модели для каждой частоты.
POSTS_PER_WEEK = {
    "1 раз в неделю": "ровно 1 пост",
    "2 раза в неделю": "ровно 2 поста",
    "3 раза в неделю": "ровно 3 поста",
    "2-3 раза в неделю": "2 или 3 поста, но не больше 3",
    "ежедневно": "ровно 7 постов",
}

MAX_MESSAGE_LENGTH = 4000


def build_system_prompt(nko_info):
    if not nko_info:
        org = (
            "Профиль организации не заполнен. Составь универсальный контент-план "
            "для небольшой НКО, которая работает с волонтёрами и подопечными."
        )
    else:
        name = nko_info.get('nko_name') or 'НКО'
        description = nko_info.get('nko_description') or 'не указано'
        audience = nko_info.get('nko_audience') or 'широкая аудитория'
        style = nko_info.get('nko_style') or 'разговорный'

        org = (
            f"Организация: «{name}».\n"
            f"Чем занимается: {description}\n"
            f"Аудитория: {audience}\n"
            f"Стиль общения: {style}\n"
            "Каждый пост плана должен быть про деятельность именно этой "
            "организации: её события, подопечных, волонтёров и результаты. "
            "Никаких абстрактных тем «про добро» и общих советов для всех НКО."
        )

    return (
        "Ты — SMM-специалист НКО и составляешь контент-план для Telegram-канала.\n"
        f"{org}\n\n"
        f"{TELEGRAM_FORMATTING_RULES}"
    )


def build_prompt(period, frequency):
    today = date.today().strftime("%d.%m.%Y")
    count = POSTS_PER_WEEK.get(frequency, "2 поста")

    return f"""\
Составь контент-план для Telegram-канала НКО на {period}.
Сегодня {today}. Начинай план с ближайшей даты после сегодняшней, не бери \
прошедшие даты.

Частота публикаций: {frequency} — {count} в неделю.

Требования:
1. Конкретные даты в формате ДД.ММ, по возрастанию.
2. Чередуй типы постов: анонс события, новость, отчёт, история волонтёра или подопечного, набор волонтёров, благодарность, полезный совет.
3. Каждый пункт привязан к деятельности организации из описания.
4. Один пункт — одна строка: «• ДД.ММ — тип: тема и суть в одном предложении».
5. Для месяца раздели план на недели заголовком «*Неделя 1*», «*Неделя 2*» и так далее.
6. В конце добавь строку «*Цель плана:* …» — одного предложения достаточно.

Не добавляй дни недели, чтобы не ошибиться в календаре. Никаких таблиц, \
колонок и символа |.

{TELEGRAM_FORMATTING_RULES}"""


def register_handlers(bot):

    @bot.message_handler(func=lambda message: message.text == "📅 Контент-план")
    async def start_content_plan(message):
        user_id = message.from_user.id

        # Отменяем предыдущие задачи пользователя
        cancel_user_tasks(user_id)

        content_plan_data[user_id] = {'step': 'get_period'}

        markup = get_content_plan_period_keyboard()
        await bot.send_message(
            message.chat.id,
            "📅 *Создание контент-плана*\n\n"
            "На какой период создать контент-план?",
            parse_mode="Markdown",
            reply_markup=markup,
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith("cp_period_"))
    async def handle_content_plan_period(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        user_id = call.from_user.id
        period = "неделю" if call.data == "cp_period_week" else "месяц"

        content_plan_data[user_id] = {'period': period, 'step': 'get_frequency'}

        markup = get_content_plan_frequency_keyboard(period)
        await bot.send_message(
            call.message.chat.id,
            f"📅 Контент-план на *{period}*\n\nКак часто планируете публиковать посты?",
            parse_mode="Markdown",
            reply_markup=markup,
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith("cp_freq_"))
    async def handle_content_plan_frequency(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        chat_id = call.message.chat.id
        user_id = call.from_user.id
        frequency = FREQUENCY_MAP.get(call.data, "2 раза в неделю")
        period = content_plan_data.get(user_id, {}).get('period', 'неделю')

        nko_info = await db.get_nko_info(user_id)
        system_prompt = build_system_prompt(nko_info)

        if not nko_info:
            await bot.send_message(
                chat_id,
                "ℹ️ Профиль организации не заполнен, поэтому план будет общим. "
                "Заполните раздел «Информация о НКО», и план станет точнее.",
            )

        async def send_result(content_plan):
            if len(content_plan) > MAX_MESSAGE_LENGTH:
                parts = [
                    content_plan[i:i + MAX_MESSAGE_LENGTH]
                    for i in range(0, len(content_plan), MAX_MESSAGE_LENGTH)
                ]
                for index, part in enumerate(parts, start=1):
                    await bot.send_message(
                        chat_id,
                        f"📅 *Контент-план (часть {index}/{len(parts)}):*\n\n{part}",
                        parse_mode="Markdown",
                    )
            else:
                await bot.send_message(
                    chat_id,
                    f"📅 *Ваш контент-план*\n\n{content_plan}",
                    parse_mode="Markdown",
                )

        await run_generation(
            bot=bot,
            chat_id=chat_id,
            user_id=user_id,
            state=content_plan_data,
            status_text="⏳ Генерирую контент-план через GigaChat AI...",
            cancel_text="❌ Генерация контент-плана отменена (запущена новая команда).",
            error_prefix="❌ Произошла ошибка при генерации контент-плана",
            produce=functools.partial(
                gigachat_rest_service.chat,
                build_prompt(period, frequency),
                system_prompt,
            ),
            on_result=send_result,
            on_finish=lambda: show_employee_menu(
                bot, chat_id, "Что-нибудь ещё?"
            ),
        )
