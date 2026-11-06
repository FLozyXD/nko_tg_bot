"""Конфигурация бота.

Все секреты читаются только из переменных окружения / файла .env.
Значений по умолчанию для токенов нет — при отсутствии переменных бот
завершится с понятной ошибкой.
"""

import os

from dotenv import load_dotenv

load_dotenv()


def get_config(key: str, default: str = "") -> str:
    value = os.getenv(key)
    if value is None or value == "" or "your_" in value or "_here" in value:
        return default
    return value


TOKEN = get_config("TOKEN")
GIGACHAT_CREDENTIALS = get_config("GIGACHAT_CREDENTIALS")
GIGACHAT_VERIFY_SSL_CERTS = (
    get_config("GIGACHAT_VERIFY_SSL_CERTS", "false").lower() == "true"
)
GIGACHAT_SCOPE = get_config("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
# Актуальный адрес API. Старый хост gigachat.devices.sberbank.ru отвечает
# на текстовые запросы, но генерация изображений (text2image) на нём
# падает с ошибкой 500.
GIGACHAT_BASE_URL = get_config("GIGACHAT_BASE_URL", "https://api.giga.chat/v1")
# GigaChat-2 поддерживает и текст, и встроенную функцию text2image.
GIGACHAT_MODEL = get_config("GIGACHAT_MODEL", "GigaChat-2")
DB_PATH = get_config("DB_PATH", "nko_bot.db")


def validate_config() -> bool:
    errors = []

    if not TOKEN:
        errors.append("TOKEN не установлен. Получите его у @BotFather в Telegram")

    if not GIGACHAT_CREDENTIALS:
        errors.append(
            "GIGACHAT_CREDENTIALS не установлен. Скопируйте Authorization key "
            "из личного кабинета GigaChat"
        )

    if errors:
        print("\n" + "=" * 60)
        print("ОШИБКА КОНФИГУРАЦИИ:")
        print("=" * 60)
        for error in errors:
            print(f"  - {error}")
        print("\nСоздайте файл .env по образцу .env.example и заполните его.")
        print("=" * 60 + "\n")
        return False

    print("Конфигурация успешно загружена")
    print(f"  Telegram Bot: {'настроен' if TOKEN else 'НЕ настроен'}")
    print(f"  GigaChat API: {GIGACHAT_BASE_URL} (модель {GIGACHAT_MODEL})")
    print("  База данных: SQLite (локальный файл)")
    print()
    return True
