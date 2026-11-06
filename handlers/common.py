"""Общие команды и обработка непонятных сообщений."""

import logging

from telebot import types

from handlers.start import show_employee_menu, show_volunteer_menu
from utils.states import cancel_user_tasks

logger = logging.getLogger(__name__)

HELP_TEXT = (
    "🤖 *Помощник НКО*\n\n"
    "*Команды*\n"
    "/start — выбрать роль заново\n"
    "/help — эта справка\n"
    "/cancel — прервать текущий сценарий\n\n"
    "*Сотруднику НКО*\n"
    "тексты, картинки, редактор, контент-план, профиль организации\n"
    "и управление мероприятиями.\n\n"
    "*Волонтёру*\n"
    "запись на мероприятия, отмена записи и тесты компетенций.\n\n"
    "Всё остальное — кнопками меню."
)


def register_handlers(bot):
    """Команды и переключение меню. Регистрируются до сценариев,
    чтобы /help и /cancel работали в любом состоянии."""

    @bot.message_handler(commands=['help'])
    async def help_command(message):
        await bot.send_message(message.chat.id, HELP_TEXT, parse_mode="Markdown")

    @bot.message_handler(commands=['cancel'])
    async def cancel_command(message):
        cancel_user_tasks(message.from_user.id)
        await bot.send_message(
            message.chat.id,
            "Сценарий прерван. Выберите роль или продолжите работу с меню.",
        )

    @bot.callback_query_handler(
        func=lambda call: call.data in ("menu_employee", "menu_volunteer")
    )
    async def switch_menu(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        cancel_user_tasks(call.from_user.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        if call.data == "menu_employee":
            await show_employee_menu(bot, call.message.chat.id)
        else:
            await show_volunteer_menu(bot, call.message.chat.id)


def register_fallback(bot):
    """Ловит всё, что не разобрали другие хендлеры. Регистрируется последним."""

    @bot.message_handler(func=lambda message: True)
    async def fallback(message):
        if not message.text:
            await bot.send_message(
                message.chat.id,
                "Пока понимаю только текст и кнопки меню. "
                "Напишите вопрос словами или выберите действие кнопкой.",
            )
            return

        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton(
                "Меню сотрудника", callback_data="menu_employee"
            ),
            types.InlineKeyboardButton(
                "Меню волонтёра", callback_data="menu_volunteer"
            ),
        )

        await bot.send_message(
            message.chat.id,
            "🤔 Не понял это сообщение.\n\n"
            "Нажмите кнопку в меню или выберите роль ниже. "
            "Справка — /help.",
            reply_markup=markup,
        )
