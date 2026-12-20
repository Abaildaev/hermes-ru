#!/usr/bin/env bash
# Запускать из учётной записи агента, без sudo. Веб-службу эта команда не запускает.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")/.." && pwd -P)"
export HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
src="$HERMES_HOME/hermes-agent"
url=${1-}
port=${2-9120}
mode=${3-fresh}
if (( EUID == 0 )); then echo 'Войдите как обычный пользователь.' >&2; exit 1; fi
if [[ "$HOME" != /* || "$HERMES_HOME" != "$HOME/.hermes" || -L "$HERMES_HOME" || -L "$src" ]]; then
    echo 'Нужна собственная папка ~/.hermes без символических ссылок.' >&2; exit 1
fi
case "$mode" in
    fresh)
        for old in config.yaml .env auth.json state.db; do
            if [[ -e "$HERMES_HOME/$old" || -L "$HERMES_HOME/$old" ]]; then
                echo 'Найден профиль с данными. Новая установка остановлена.' >&2; exit 1
            fi
        done
        [[ ! -e "$HOME/.local/bin/hermes" && ! -L "$HOME/.local/bin/hermes" ]] || { echo 'Уже есть Hermes, установка остановлена.' >&2; exit 1; } ;;
    preserve) [[ -s "$HERMES_HOME/config.yaml" ]] || { echo 'Нет настроек для переноса.' >&2; exit 1; } ;;
    *) echo 'Укажите fresh или preserve.' >&2; exit 1 ;;
esac
mkdir -p "$HOME/.local/bin" "$HERMES_HOME"
chmod 700 "$HERMES_HOME"
if [[ ! -d "$src" ]]; then bash "$here/deploy/prepare.sh" "$src"; fi
cd "$src"
pin=a6a705983d77be85fa50121eb5f7768f4f6c321d
[[ "$(cat .ru-upstream)" == "$pin" ]]
[[ "$(sha256sum "$here/patches/hermes-ru.patch" | cut -d' ' -f1)" == "$(cat .ru-patch)" ]]
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV CONDA_PREFIX
export PYTHONDONTWRITEBYTECODE=1
# Системный Python загружает только pm. Сам Hermes использует его штатный управляемый Python.
boot=${HERMES_BOOTSTRAP_PYTHON:-/usr/bin/python3}
"$boot" -m pm.cli install
py=$("$boot" -c 'from pm.environments import project_python; from pathlib import Path; print(project_python(Path.cwd()))')
test -x "$py"
test -x "$src/.hermes/bin/hermes"
export PATH="$("$boot" -m pm.cli env | "$boot" -c 'import sys,json;print(json.load(sys.stdin)["PATH"])'):$HOME/.local/bin:$PATH"
if [[ ! -s apps/desktop/dist-webapp/index.html ]]; then
    # На VPS с нехваткой памяти ограничиваем параллелизм сборщика.
    export RAYON_NUM_THREADS=2 GOMAXPROCS=2
    node apps/desktop/scripts/build-webapp.mjs
fi
test -s apps/desktop/dist-webapp/index.html
"$py" scripts/write_install_stamp.py --output install-stamp.json --commit "$pin" --commit-date 1797748423 \
    --base-version 1.0.8 --display-version 1.0.8+ru --dirty --source hermes-ru --branch hermes-ru --update-mechanism external
"$py" - "$url" "$port" "$mode" < "$here/deploy/profile.py"
"$py" -m tools.skills_sync
if [[ ! -e "$HOME/.local/bin/hermes" ]]; then
    ln -s "$src/.hermes/bin/hermes" "$HOME/.local/bin/hermes"
fi
for name in hermes-agent hermes-acp; do
    binary=hermes
    [[ "$name" != hermes-acp ]] || binary=hermes-acp
    if [[ -x "$src/.hermes/bin/$binary" && ! -e "$HOME/.local/bin/$name" && ! -L "$HOME/.local/bin/$name" ]]; then
        ln -s "$src/.hermes/bin/$binary" "$HOME/.local/bin/$name"
    fi
done
"$HOME/.local/bin/hermes" --version
printf 'Готово. Перед внешним доступом задайте пароль веб-приложения и настройте HTTPS.\n'
