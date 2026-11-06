import logging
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
BASE_URL = "https://gigachat.devices.sberbank.ru/api/v1"
MODEL = "GigaChat"


class GigaChatRestAPI:

    def __init__(self):
        self.credentials = config.GIGACHAT_CREDENTIALS
        self.scope = config.GIGACHAT_SCOPE
        self.base_url = BASE_URL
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

    def chat(self, message, system_prompt=None):
        if not self.access_token:
            self.access_token = self.get_token()
            if not self.access_token:
                return "Ошибка: не удалось получить токен доступа GigaChat"

        url = f"{self.base_url}/chat/completions"
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json',
        }

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        messages.append({"role": "user", "content": message})

        data = {
            "model": MODEL,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 1000,
        }

        try:
            response = requests.post(
                url, headers=headers, json=data, verify=VERIFY_SSL, timeout=60
            )

            # Токен живёт 30 минут: при 401 берём новый и повторяем запрос
            if response.status_code == 401:
                self.access_token = self.get_token()
                if self.access_token:
                    headers['Authorization'] = f'Bearer {self.access_token}'
                    response = requests.post(
                        url, headers=headers, json=data,
                        verify=VERIFY_SSL, timeout=60,
                    )

            response.raise_for_status()
            result = response.json()

            if result.get('choices'):
                return result['choices'][0]['message']['content']

            logger.warning("Некорректный ответ GigaChat: %s", result)
            return "Ошибка: некорректный ответ от GigaChat"

        except Exception as e:
            logger.exception("Ошибка запроса к GigaChat")
            return f"Ошибка генерации: {str(e)}"


gigachat_rest_service = GigaChatRestAPI()
