"""Форматирование данных для сообщений бота."""

from datetime import datetime


def format_event_date(event_date):
    """Привести дату мероприятия из SQLite к виду ДД.ММ.ГГГГ ЧЧ:ММ."""
    if not event_date:
        return "Не указана"
    try:
        return datetime.fromisoformat(event_date).strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return event_date
