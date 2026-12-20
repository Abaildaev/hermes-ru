"""Настройка нового профиля или согласованный перенос на том же компьютере."""
from pathlib import Path
from urllib.parse import urlsplit
import os
import sys

from hermes_cli.config import DEFAULT_CONFIG, atomic_config_write, require_readable_config_before_write
from hermes_cli.ru_catalog import MODELS

path = Path(os.environ["HERMES_HOME"]) / "config.yaml"
url, port, action = sys.argv[1:]
origin = urlsplit(url)
if (url and (origin.scheme != "https" or not origin.hostname or origin.username or origin.password
             or origin.path or origin.query or origin.fragment)) or not 1024 <= int(port) <= 65535:
    raise SystemExit("Укажите HTTPS-адрес без пути и параметров и свободный локальный порт.")
if path.is_symlink() or action not in {"fresh","preserve"}:
    raise SystemExit("Проверьте путь профиля и способ установки.")
if action == "fresh":
    if path.exists():
        raise SystemExit("Профиль уже настроен. Перезапись остановлена.")
    config = {
        "_config_version": DEFAULT_CONFIG["_config_version"],
        "agent": {"reasoning_effort": "low"},
        "model": {"provider": "openuncensored", "default": MODELS["openuncensored"][0]},
    }
else:
    if not path.is_file():
        raise SystemExit("Не найден профиль для переноса.")
    config = require_readable_config_before_write(path)
    model = config.get("model", {})
    if not isinstance(model, dict) or model.get("default") not in MODELS.get(model.get("provider"), ()):
        raise SystemExit("В текущем профиле выбрана другая модель. Уточните у владельца выбор модели.")
    if config.get("fallback_providers"):
        raise SystemExit("Уточните с владельцем сохранённые резервные провайдеры.")
config.setdefault("display", {})["language"] = "ru"
webapp = config.setdefault("webapp", {})
if webapp.get("public_url") and webapp["public_url"] != url:
    raise SystemExit("Профиль зарегистрирован на другом адресе. Перезапись остановлена.")
webapp.update(enabled=True, host="127.0.0.1", port=int(port))
if url:
    webapp["public_url"] = url
config.setdefault("dashboard", {})["trusted_proxies"] = ["127.0.0.1"]
atomic_config_write(path, config, create_only=(action == "fresh"))
path.chmod(0o600)
