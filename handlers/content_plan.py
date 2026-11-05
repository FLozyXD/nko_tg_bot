import functools

from telebot import types

import db
from gigachat_rest_api import gigachat_rest_service
from handlers.start import show_employee_menu
from utils.generation import run_generation
from utils.keyboards import (
    get_content_plan_frequency_keyboard,
    get_content_plan_period_keyboard,
)
from utils.states import cancel_user_tasks, content_plan_data

FREQUENCY_MAP = {
    "cp_freq_1pw": "1 раз в неделю",
    "cp_freq_2pw": "2 раза в неделю",
    "cp_freq_3pw": "3 раза в неделю",
    "cp_freq_2-3pw": "2-3 раза в неделю",
    "cp_freq_daily": "ежедневно",
}


def build_system_prompt(nko_info):
    if not nko_info:
        return "Ты - SMM-специалист для НКО. Создавай качественный контент-план."

    name = nko_info.get('nko_name', 'НКО')
    description = nko_info.get('nko_description', '')

    return (
        f'Ты - SMM-специалист организации "{name}". {description}\n'
        "Создавай эффективный контент-план."
    )


def build_prompt(period, frequency):
    return f"""Создай контент-план для Telegram-канала НКО на {period}.
Частота: {frequency}

Требования:
1. Конкретные даты
2. Категория/тип поста
3. Разнообразие (анонсы, новости, отчёты, истории)
4. Интересно для аудитории

Формат:
ДАТА | ТИП | ОПИСАНИЕ"""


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

        async def send_result(content_plan):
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
