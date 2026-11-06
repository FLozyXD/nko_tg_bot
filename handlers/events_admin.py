"""Мероприятия со стороны сотрудника НКО: создание и список записавшихся."""

import logging
from datetime import datetime

from telebot import types

import db
from handlers.start import show_employee_menu
from utils.formatting import format_event_date
from utils.keyboards import (
    get_event_creation_cancel_keyboard,
    get_event_creation_confirm_keyboard,
    get_events_admin_keyboard,
)
from utils.states import cancel_user_tasks, event_creation_data

logger = logging.getLogger(__name__)

DATE_FORMATS = ("%d.%m.%Y %H:%M", "%d.%m.%Y %H.%M", "%d.%m.%y %H:%M")

CANCEL_BUTTON = "❌ Отмена"

STEPS = {
    'title': "Шаг 1/5: Введите название мероприятия:",
    'description': "Шаг 2/5: Добавьте описание — что будут делать волонтёры:",
    'date': "Шаг 3/5: Укажите дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ:",
    'location': "Шаг 4/5: Укажите место проведения:",
    'max_volunteers': (
        "Шаг 5/5: Сколько волонтёров нужно?\n"
        "Отправьте число или «0», если ограничения нет."
    ),
}


def parse_event_date(text):
    """Разобрать дату из сообщения. Возвращает datetime или None."""
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_max_volunteers(text):
    """Разобрать лимит волонтёров. Возвращает (успех, значение или ошибку)."""
    text = text.strip().lower()
    if text in ("0", "нет", "без ограничений", "без лимита"):
        return True, None
    try:
        value = int(text)
    except ValueError:
        return False, "Нужно целое число или «0» без ограничения."
    if value < 0:
        return False, "Число не может быть отрицательным."
    return True, value or None


def format_draft(data):
    """Текст подтверждения перед публикацией."""
    limit = data.get('max_volunteers')
    return (
        "Проверьте мероприятие:\n\n"
        f"Название: {data['title']}\n"
        f"Описание: {data['description']}\n"
        f"Дата: {format_event_date(data['event_date'])}\n"
        f"Место: {data['location']}\n"
        f"Волонтёров: {limit if limit else 'без ограничений'}\n\n"
        "Опубликовать?"
    )


async def send_events_admin(bot, chat_id):
    await bot.send_message(
        chat_id,
        "🗓 *Мероприятия*\n\n"
        "Здесь можно создать новое событие и посмотреть, кто записался.",
        parse_mode="Markdown",
        reply_markup=get_events_admin_keyboard(),
    )


def register_handlers(bot):

    @bot.message_handler(func=lambda message: message.text == "🗓 Мероприятия")
    async def events_admin_menu(message):
        cancel_user_tasks(message.from_user.id)
        await send_events_admin(bot, message.chat.id)

    @bot.callback_query_handler(func=lambda call: call.data == "event_admin_create")
    async def start_event_creation(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        user_id = call.from_user.id
        cancel_user_tasks(user_id)
        event_creation_data[user_id] = {'step': 'title'}

        await bot.send_message(
            call.message.chat.id,
            STEPS['title'],
            reply_markup=get_event_creation_cancel_keyboard(),
        )

    @bot.message_handler(func=lambda message: message.from_user.id in event_creation_data)
    async def process_event_creation(message):
        user_id = message.from_user.id
        chat_id = message.chat.id
        data = event_creation_data[user_id]
        text = (message.text or "").strip()

        if text == CANCEL_BUTTON:
            event_creation_data.pop(user_id, None)
            await show_employee_menu(bot, chat_id, "Создание мероприятия отменено.")
            return

        step = data['step']

        if step == 'confirm':
            await bot.send_message(
                chat_id,
                "Нажмите «✅ Опубликовать» или «❌ Отмена» под сообщением выше.",
            )
            return

        if step == 'title':
            if len(text) < 3:
                await bot.send_message(chat_id, "Название слишком короткое. Введите ещё раз:")
                return
            data['title'] = text
            data['step'] = 'description'

        elif step == 'description':
            data['description'] = text or "—"
            data['step'] = 'date'

        elif step == 'date':
            parsed = parse_event_date(text)
            if not parsed:
                await bot.send_message(
                    chat_id,
                    "Не понял дату. Пример: 15.12.2026 18:30",
                )
                return
            if parsed <= datetime.now():
                await bot.send_message(
                    chat_id,
                    "Эта дата уже прошла. Укажите будущую дату и время:",
                )
                return
            data['event_date'] = parsed.isoformat()
            data['step'] = 'location'

        elif step == 'location':
            if not text:
                await bot.send_message(chat_id, "Укажите место проведения:")
                return
            data['location'] = text
            data['step'] = 'max_volunteers'

        elif step == 'max_volunteers':
            ok, value = parse_max_volunteers(text)
            if not ok:
                await bot.send_message(chat_id, value)
                return
            data['max_volunteers'] = value
            data['step'] = 'confirm'

            await bot.send_message(
                chat_id,
                format_draft(data),
                reply_markup=get_event_creation_confirm_keyboard(),
            )
            return

        await bot.send_message(chat_id, STEPS[data['step']])

    # Кнопка отмены вне сценария (например, после /cancel)
    @bot.message_handler(func=lambda message: message.text == CANCEL_BUTTON)
    async def cancel_button_outside_flow(message):
        cancel_user_tasks(message.from_user.id)
        await show_employee_menu(bot, message.chat.id, "Действие отменено.")

    @bot.callback_query_handler(func=lambda call: call.data == "event_admin_publish")
    async def publish_event(call: types.CallbackQuery):
        user_id = call.from_user.id
        data = event_creation_data.get(user_id)

        if not data or data.get('step') != 'confirm':
            await bot.answer_callback_query(
                call.id, "Черновик не найден, начните заново", show_alert=True
            )
            return

        success, result = await db.create_event(
            title=data['title'],
            description=data['description'],
            event_date=data['event_date'],
            location=data['location'],
            max_volunteers=data['max_volunteers'],
        )
        event_creation_data.pop(user_id, None)
        await bot.delete_message(call.message.chat.id, call.message.message_id)

        if success:
            await bot.answer_callback_query(
                call.id, "✅ Мероприятие опубликовано", show_alert=True
            )
            await show_employee_menu(
                bot,
                call.message.chat.id,
                f"Мероприятие «{data['title']}» опубликовано.",
            )
        else:
            await bot.answer_callback_query(
                call.id, f"❌ {result}", show_alert=True
            )
            await show_employee_menu(bot, call.message.chat.id)

    @bot.callback_query_handler(func=lambda call: call.data == "event_admin_cancel")
    async def cancel_event_creation(call: types.CallbackQuery):
        event_creation_data.pop(call.from_user.id, None)
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)
        await show_employee_menu(bot, call.message.chat.id, "Создание мероприятия отменено.")

    @bot.callback_query_handler(func=lambda call: call.data == "event_admin_registrations")
    async def show_events_for_registrations(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)

        events = await db.get_upcoming_events()
        if not events:
            await bot.edit_message_text(
                "Пока нет предстоящих мероприятий.",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=types.InlineKeyboardMarkup().add(
                    types.InlineKeyboardButton(
                        "🔙 Назад", callback_data="event_admin_back"
                    )
                ),
            )
            return

        markup = types.InlineKeyboardMarkup()
        for event in events:
            markup.add(types.InlineKeyboardButton(
                f"👥 {event['title']} ({event['registered_count']})",
                callback_data=f"event_registrations_{event['event_id']}",
            ))
        markup.add(types.InlineKeyboardButton(
            "🔙 Назад", callback_data="event_admin_back"
        ))

        await bot.edit_message_text(
            "👥 *Записавшиеся по мероприятиям*\n\nВыберите мероприятие:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="Markdown",
            reply_markup=markup,
        )

    @bot.callback_query_handler(func=lambda call: call.data.startswith("event_registrations_"))
    async def show_event_registrations(call: types.CallbackQuery):
        event_id = int(call.data.split("_")[2])
        event = await db.get_event(event_id)
        if not event:
            await bot.answer_callback_query(
                call.id, "Мероприятие не найдено", show_alert=True
            )
            return

        await bot.answer_callback_query(call.id)
        registrations = await db.get_event_registrations(event_id)

        if not registrations:
            text = (
                f"👥 *{event['title']}*\n"
                f"📅 {format_event_date(event['event_date'])}\n\n"
                "Пока никто не записался."
            )
        else:
            lines = [
                f"👥 *{event['title']}*",
                f"📅 {format_event_date(event['event_date'])}",
                f"Записалось: *{len(registrations)}*",
                "",
            ]
            for number, registration in enumerate(registrations, start=1):
                lines.append(
                    f"{number}. {await format_participant(bot, registration['user_id'])}"
                )
            text = "\n".join(lines)

        markup = types.InlineKeyboardMarkup().add(
            types.InlineKeyboardButton(
                "🔙 К списку мероприятий", callback_data="event_admin_registrations"
            )
        )

        await bot.edit_message_text(
            text,
            call.message.chat.id,
            call.message.message_id,
            parse_mode="Markdown",
            reply_markup=markup,
        )

    @bot.callback_query_handler(func=lambda call: call.data == "event_admin_back")
    async def back_to_events_admin(call: types.CallbackQuery):
        await bot.answer_callback_query(call.id)
        await bot.delete_message(call.message.chat.id, call.message.message_id)
        await send_events_admin(bot, call.message.chat.id)


async def format_participant(bot, user_id):
    """Имя и username участника; при недоступности — только id."""
    try:
        chat = await bot.get_chat(user_id)
    except Exception:
        logger.debug("Не удалось получить данные пользователя %s", user_id, exc_info=True)
        return f"Пользователь {user_id}"

    name = " ".join(
        part for part in (chat.first_name, getattr(chat, "last_name", None)) if part
    )
    username = getattr(chat, "username", None)
    if username:
        return f"{name} (@{username})" if name else f"@{username}"
    return name or f"Пользователь {user_id}"
