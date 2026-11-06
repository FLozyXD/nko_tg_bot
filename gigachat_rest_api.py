import logging
import re
import uuid

import requests
import urllib3

import config

logger = logging.getLogger(__name__)

# Проверка сертификата управляется флагом GIGACHAT_VERIFY_SSL_CERTS:
# false нужен только для локальной отладки (сертификат Минцифры не установлен).
VERIFY_SSL = config.GIGACHAT_VERIFY_SSL_CERTS
if not VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TOKEN_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
MODEL = config.GIGACHAT_MODEL

# Изображения генерируются встроенной функцией text2image: модель возвращает
# идентификатор файла внутри тега <img src="...">.
IMAGE_SYSTEM_PROMPT = (
    "Ты — иллюстратор. Создай одно изображение по описанию пользователя. "
    "Без текста, надписей, логотипов и водяных знаков. "
    "Естественные цвета, цельная композиция, без коллажей и рамок."
)
IMAGE_FILE_PATTERN = re.compile(r'<img src="([^"]+)"')


class GigaChatRestAPI:

    def __init__(self):
        self.credentials = config.GIGACHAT_CREDENTIALS
        self.scope = config.GIGACHAT_SCOPE
        self.base_url = config.GIGACHAT_BASE_URL.rstrip("/")
        self.access_token = None

    def get_token(self):
        headers = {
            'Authorization': f'Bearer {self.credentials}',
            'RqUID': str(uuid.uuid4()),
            'Content-Type': 'application/x-www-form-urlencoded',
        }
        data = {'scope': self.scope}

        try:
            response = requests.post(
                TOKEN_URL,
                headers=headers,
                data=data,
                verify=VERIFY_SSL,
                timeout=30,
            )
            response.raise_for_status()
            return response.json()['access_token']
        except Exception:
            logger.exception("Не удалось получить токен GigaChat")
            return None

    def _auth_headers(self):
        return {'Authorization': f'Bearer {self.access_token}'}

    def _refresh_token(self):
        self.access_token = self.get_token()
        return self.access_token

    @staticmethod
    def _error_text(response):
        """Короткое описание ошибки из тела ответа GigaChat."""
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        detail = payload.get("message") or getattr(response, "reason", "") or ""
        return f"HTTP {response.status_code}: {detail}".strip()

    def _post(self, path, payload, timeout=60):
        """POST к GigaChat с автоматическим обновлением токена при 401."""
        if not self.access_token and not self._refresh_token():
            raise RuntimeError("не удалось получить токен доступа GigaChat")

        url = f"{self.base_url}{path}"
        headers = {**self._auth_headers(), 'Content-Type': 'application/json'}
        response = requests.post(
            url, headers=headers, json=payload, verify=VERIFY_SSL, timeout=timeout
        )

        # Токен живёт 30 минут: при 401 берём новый и повторяем запрос
        if response.status_code == 401 and self._refresh_token():
            headers = {**self._auth_headers(), 'Content-Type': 'application/json'}
            response = requests.post(
                url, headers=headers, json=payload,
                verify=VERIFY_SSL, timeout=timeout,
            )

        if response.status_code >= 400:
            raise RuntimeError(self._error_text(response))
        return response

    def chat(self, message, system_prompt=None):
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": message})

        payload = {
            "model": MODEL,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 1000,
        }

        try:
            result = self._post("/chat/completions", payload).json()
            if result.get('choices'):
                return result['choices'][0]['message']['content']

            logger.warning("Некорректный ответ GigaChat: %s", result)
            return "Ошибка: некорректный ответ от GigaChat"

        except Exception as e:
            logger.exception("Ошибка запроса к GigaChat")
            return f"Ошибка генерации: {str(e)}"

    def generate_image(self, prompt):
        """Сгенерировать изображение по описанию и вернуть его байты (JPG)."""
        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": IMAGE_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "function_call": "auto",
        }

        try:
            response = self._post("/chat/completions", payload, timeout=120)
        except Exception as e:
            logger.exception("Ошибка запроса генерации изображения")
            raise RuntimeError(f"GigaChat не принял запрос: {e}") from e

        choices = response.json().get('choices') or []
        content = ""
        if choices:
            content = choices[0]['message'].get('content') or ""

        match = IMAGE_FILE_PATTERN.search(content)
        if not match:
            logger.warning("GigaChat не вернул изображение: %s", content[:300])
            raise RuntimeError(
                "GigaChat не вернул изображение. "
                "Попробуйте изменить описание и повторить."
            )

        file_id = match.group(1)
        logger.info("Изображение создано, file_id=%s", file_id)
        return self._download_file(file_id)

    def _download_file(self, file_id):
        """Скачать файл изображения по его идентификатору."""
        if not self.access_token and not self._refresh_token():
            raise RuntimeError("не удалось получить токен доступа GigaChat")

        url = f"{self.base_url}/files/{file_id}/content"
        headers = {**self._auth_headers(), 'Accept': 'application/jpg'}
        response = requests.get(
            url, headers=headers, verify=VERIFY_SSL, timeout=60
        )

        if response.status_code == 401 and self._refresh_token():
            headers = {**self._auth_headers(), 'Accept': 'application/jpg'}
            response = requests.get(
                url, headers=headers, verify=VERIFY_SSL, timeout=60
            )

        if response.status_code >= 400:
            raise RuntimeError(self._error_text(response))
        return response.content


gigachat_rest_service = GigaChatRestAPI()
