"""Минимальный клиент GigaChat API. Только стандартная библиотека Python: ничего ставить не нужно.

Настройки берутся из файла .env (см. .env.example) или из переменных окружения.
Ключ авторизации никогда не должен попадать в репозиторий.
"""
from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"


class GigaChatError(Exception):
    """Понятная человеку ошибка при работе с GigaChat."""


def load_env_file(path: Path) -> None:
    """Читает строки КЛЮЧ=значение из .env. Уже заданные переменные не перезаписывает."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class GigaChat:
    def __init__(self):
        env = os.environ.get
        self.auth_key = env("GIGACHAT_AUTH_KEY")
        if not self.auth_key:
            raise GigaChatError(
                "Не найден ключ авторизации. Создайте файл .env рядом с main.py "
                "и впишите строку GIGACHAT_AUTH_KEY=ваш_ключ (см. ЗАПУСК.md)."
            )
        self.scope = env("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
        self.model = env("GIGACHAT_MODEL", "GigaChat-2-Pro")
        self.base_url = env("GIGACHAT_BASE_URL", "https://api.giga.chat/v1").rstrip("/")
        self._ctx = self._make_ssl_context(
            verify=env("GIGACHAT_VERIFY_SSL", "true").lower() not in ("false", "0", "no"),
            ca_bundle=env("GIGACHAT_CA_BUNDLE"),
        )
        self._token = None
        self._token_expires = 0.0

    @staticmethod
    def _make_ssl_context(verify: bool, ca_bundle: str | None) -> ssl.SSLContext:
        if not verify:
            # Только для демо: соединение не проверяет, что на том конце настоящий сервер.
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            return ctx
        ctx = ssl.create_default_context()
        if ca_bundle:
            ctx.load_verify_locations(cafile=ca_bundle)
        return ctx

    def _send(self, req: urllib.request.Request, retries: int = 3) -> dict:
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=60, context=self._ctx) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")[:300]
                if e.code == 429 and attempt < retries - 1:
                    time.sleep(2 * (attempt + 1))  # на бесплатном тарифе один запрос за раз
                    continue
                raise GigaChatError(f"GigaChat вернул ошибку {e.code}: {body}") from e
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLCertVerificationError):
                    raise GigaChatError(
                        "Не удалось проверить сертификат сервера. Установите корневой сертификат "
                        "Минцифры (GIGACHAT_CA_BUNDLE) или, только для демо, "
                        "поставьте GIGACHAT_VERIFY_SSL=false в .env."
                    ) from e
                raise GigaChatError(f"Нет связи с GigaChat: {e.reason}") from e
        raise GigaChatError("Не удалось получить ответ от GigaChat.")

    def _get_token(self) -> str:
        if self._token and time.time() < self._token_expires - 60:
            return self._token
        req = urllib.request.Request(
            OAUTH_URL,
            data=urllib.parse.urlencode({"scope": self.scope}).encode(),
            method="POST",
            headers={
                "Authorization": f"Basic {self.auth_key}",
                "RqUID": str(uuid.uuid4()),
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
        )
        body = self._send(req)
        self._token = body["access_token"]
        expires = float(body.get("expires_at", 0))
        if expires > 1e12:  # время может прийти в миллисекундах
            expires /= 1000
        self._token_expires = expires or time.time() + 25 * 60
        return self._token

    def complete(self, system: str, user: str) -> str:
        """Один запрос к модели: системная инструкция + сообщение пользователя -> текст ответа."""
        payload = {
            "model": self.model,
            "temperature": 0,  # чтобы один и тот же случай решался одинаково
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._get_token()}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        body = self._send(req)
        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise GigaChatError("Неожиданный формат ответа GigaChat.") from e
