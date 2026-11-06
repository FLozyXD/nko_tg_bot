"""Состояния диалогов и активные задачи пользователей."""

user_data_collector = {}
text_generation_data = {}
image_generation_data = {}
text_editor_data = {}
content_plan_data = {}
event_creation_data = {}

# Хранилище активных задач для отмены
active_tasks = {}

# Все сценарии, которые могут ждать сообщение от пользователя.
_SCENARIO_STATES = (
    user_data_collector,
    text_generation_data,
    image_generation_data,
    text_editor_data,
    content_plan_data,
    event_creation_data,
)


def is_active_state(user_id, state):
    """True, если у пользователя активно ровно это состояние.

    Нужно для message-хендлеров: они не должны перехватывать сообщение, если
    пользователь параллельно находится в другом сценарии.
    """
    if user_id not in state:
        return False
    return not any(
        user_id in other for other in _SCENARIO_STATES if other is not state
    )


def cancel_user_tasks(user_id):
    """Отменяет все активные задачи пользователя и очищает его состояния."""
    # Отменяем активную задачу, если она есть
    if user_id in active_tasks:
        task = active_tasks[user_id]
        if not task.done():
            task.cancel()
        del active_tasks[user_id]

    # Очищаем все состояния пользователя
    for state in _SCENARIO_STATES:
        state.pop(user_id, None)
