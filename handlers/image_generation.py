import functools
from io import BytesIO

from kandinsky_api import kandinsky_service
from handlers.start import show_employee_menu
from utils.generation import run_generation
from utils.states import (
    cancel_user_tasks,
    image_generation_data,
    is_active_state,
)

IMAGE_SIZE = 1024


def register_handlers(bot):

    @bot.message_handler(func=lambda message: message.text == "🎨 Генерация картинки")
    async def start_image_generation(message):
        user_id = message.from_user.id

        # Отменяем предыдущие задачи пользователя
        cancel_user_tasks(user_id)

        image_generation_data[user_id] = {'step': 'get_description'}

        await bot.send_message(
            message.chat.id,
            "🎨 *Генерация изображения*\n\n"
            "Опишите, какое изображение вы хотите получить.\n\n"
            "Например: _\"Волонтёры помогают пожилым людям, тёплая атмосфера, светлые тона\"_\n\n"
            "⚡ Генерация займёт 30-60 секунд.",
            parse_mode="Markdown",
        )

    @bot.message_handler(
        func=lambda message: is_active_state(
            message.from_user.id, image_generation_data
        )
    )
    async def process_image_generation(message):
        user_id = message.from_user.id
        chat_id = message.chat.id
        description = message.text

        async def send_result(image_data):
            photo = BytesIO(image_data)
            photo.name = 'generated_image.jpg'

            await bot.send_photo(
                chat_id,
                photo,
                caption=f"🎨 *Готово!*\n\n_Промпт: {description}_",
                parse_mode="Markdown",
            )

        await run_generation(
            bot=bot,
            chat_id=chat_id,
            user_id=user_id,
            state=image_generation_data,
            status_text=(
                "⏳ Генерирую изображение через Kandinsky AI...\n"
                "Это может занять до 1 минуты. Пожалуйста, подождите."
            ),
            cancel_text="❌ Генерация картинки отменена (запущена новая команда).",
            error_prefix=(
                "❌ Ошибка при генерации изображения. "
                "Попробуйте изменить описание или повторить позже"
            ),
            produce=functools.partial(
                kandinsky_service.generate_image,
                description,
                IMAGE_SIZE,
                IMAGE_SIZE,
            ),
            on_result=send_result,
            on_finish=lambda: show_employee_menu(
                bot, chat_id, "Что-нибудь ещё?"
            ),
        )
