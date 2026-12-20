"""Единственный список провайдеров и доступных моделей панели и агента."""
import base64
from dataclasses import asdict, dataclass
import re

ENDPOINTS = {
    "ou": "https://api.openuncensored.com/v1/chat/completions",
    "ds": "https://api.deepseek.com/chat/completions",
}
MAX_IMAGE = 8 * 1024 * 1024
MAX_TEXT = 32000


class Problem(Exception):
    """Только сообщения, которые безопасно показывать владельцу."""


@dataclass(frozen=True)
class Model:
    id: str
    label: str
    provider: str
    vision: bool = False
    context: int = 1_000_000


OPTIONS = (
    Model("deepseek-v4.1-flash-1214-uncensored", "DeepSeek V4.1 Flash 1214", "ou", True),
    Model("kimi-k3.1-pro-uncensored", "Kimi K3.1 Pro", "ou"),
    Model("muse-glimmer-1.5-30b-uncensored", "Muse Glimmer 1.5 30B", "ou", False, 262144),
    Model("glm-5.3-flash-uncensored", "GLM 5.3 Flash", "ou"),
    Model("deepseek-flash", "DeepSeek Flash · оригинал", "ds", True),
)
MODELS = {m.id: m for m in OPTIONS}
PUBLIC = [asdict(m) for m in OPTIONS]


def choose(name):
    if not isinstance(name, str) or name not in MODELS:
        raise Problem("Выберите модель из списка.")
    return MODELS[name]


def secret(provider, value):
    if provider not in ENDPOINTS or not isinstance(value, str):
        raise Problem("Неизвестный провайдер.")
    prefix = "ou-" if provider == "ou" else "sk-"
    key = value.strip()
    if not re.fullmatch(prefix + r"[a-zA-Z0-9_.~-]{10,490}", key):
        raise Problem(f"Проверьте ключ. Он должен начинаться с {prefix} и не содержать пробелов.")
    return key


def picture(value, model):
    if value is None:
        return None
    if not model.vision:
        raise Problem("Эта модель работает с текстом. Для фото выберите один из вариантов DeepSeek.")
    if not isinstance(value, str):
        raise Problem("Нужен файл PNG, JPEG или WebP.")
    kind, _, content = value.partition(",")
    if kind not in {"data:image/png;base64","data:image/jpeg;base64","data:image/webp;base64"}:
        raise Problem("Поддерживаются только PNG, JPEG и WebP.")
    try:
        raw = base64.b64decode(content, validate=True)
    except ValueError:
        raise Problem("Не удалось прочитать вложение.") from None
    if len(raw) > MAX_IMAGE:
        raise Problem("Размер фото превышает 8 МБ.")
    valid = (kind == "data:image/png;base64" and raw.startswith(b"\x89PNG\r\n\x1a\n")
             or kind == "data:image/jpeg;base64" and raw.startswith(b"\xff\xd8\xff")
             or kind == "data:image/webp;base64" and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    if not valid:
        raise Problem("Формат фото не совпадает с его содержимым.")
    return value


def incoming(data, model):
    text = data.get("text", "")
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise Problem("В одном сообщении может быть до 32 000 символов.")
    text = text.strip()
    photo = picture(data.get("image"), model)
    if not text and not photo:
        raise Problem("Напишите сообщение или прикрепите фото.")
    return text, photo
