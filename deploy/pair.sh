#!/usr/bin/env bash
# Две программы для одного владельца. Ubuntu 24.04 amd64, обычный пользователь.
# Системные пакеты и nginx устанавливает администратор отдельно.
set -euo pipefail
umask 077
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# = 2 ]] || fail 'Укажите действие prepare, owner, start или check и IPv4 этого VPS.'
action=$1
ip=$2
case "$action" in prepare|owner|start|check) ;; *) fail 'Неизвестное действие.' ;; esac
(( EUID != 0 )) || fail 'Запускайте из учётной записи служб без sudo.'
[[ "$HOME" = "/home/$(id -un)" && "$(realpath "$HOME")" = "$HOME" && -O "$HOME" ]] || fail 'Проверьте домашнюю папку пользователя.'
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
export HERMES_HOME="$HOME/.hermes"
export LANG=C.UTF-8
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV CONDA_PREFIX PORT SELLER_DATA
here="$(cd "$(dirname "$0")" && pwd -P)"
crm="$HOME/ai-recruiter"
source_dir="$HERMES_HOME/hermes-agent"
unit="$HOME/.config/systemd/user/hermes-gateway.service"
pin=cfee1c3e9808ac30b1e0c1121cfe48068d9afc57
python3 - "$ip" <<'PY'
from ipaddress import IPv4Address
from socket import socket
import sys
try:
    ip = IPv4Address(sys.argv[1])
    if ip.is_loopback or ip.is_multicast or ip.is_unspecified or ip.is_link_local or ip.is_reserved:
        raise ValueError()
    with socket() as address:
        address.bind((str(ip),0))
except (ValueError,OSError):
    raise SystemExit('Укажите IPv4 сетевого интерфейса этого сервера.') from None
PY
cd "$HOME"
systemctl --user show --property=Version >/dev/null
[[ "$(loginctl show-user "$(id -un)" -p Linger --value)" = yes ]] || fail 'Нужен loginctl enable-linger для пользователя служб.'
crm_check() { (cd "$crm" && sha256sum -c --quiet "$here/crm.sha256"); }
verify_release() {
    crm_check
    [[ "$(cat "$source_dir/.ru-upstream")" = a6a705983d77be85fa50121eb5f7768f4f6c321d ]]
    [[ "$(cat "$source_dir/.ru-patch")" = "$(sha256sum "$here/../patches/hermes-ru.patch" | cut -d' ' -f1)" ]]
    [[ -s "$source_dir/apps/desktop/dist-webapp/index.html" && -x "$HOME/.local/bin/hermes" ]]
}
if [[ "$action" = prepare ]]; then
    for path in "$crm" "$HERMES_HOME" "$unit" "$HOME/.config/systemd/user/ai-seller.service" "$HOME/.local/bin/hermes"; do
        [[ ! -e "$path" && ! -L "$path" ]] || fail "Найдена существующая установка в $path. Сначала проверьте данные."
    done
    for name in hermes-gateway ai-seller;do
        [[ "$(systemctl --user show "$name.service" -p LoadState --value)" = not-found ]] || fail "Найдена служба $name."
    done
    python3 - <<'PY'
from socket import socket
for port in (8770, 9120):
    try:
        with socket() as probe:
            probe.bind(('127.0.0.1', port))
    except OSError:
        raise SystemExit(f'Порт {port} занят или недоступен. Проверьте действующую службу перед установкой.') from None
PY
    export GIT_TERMINAL_PROMPT=0
    git -c credential.helper= -c transfer.fsckObjects=true clone --no-tags --single-branch --branch hermes-install \
        https://github.com/Abaildaev/ai-recruiter.git "$crm"
    git -C "$crm" checkout -q --detach "$pin"
    [[ "$(git -C "$crm" rev-parse HEAD)" = "$pin" ]]
    crm_check
    bash "$here/install.sh" "https://$ip:8443" 9120 fresh
    verify_release
    hermes pm doctor
    (cd "$crm" && bash install.sh && bash install.sh --check)
    "$HERMES_HOME/scripts/ai-seller" domain "$ip" >/dev/null
    install -Dm600 "$here/hermes-gateway.service" "$unit"
    systemctl --user daemon-reload
    printf '%s\n' 'CRM установлена локально. Задайте два отдельных пароля и выполните start. Внешний доступ включайте только после этого.'
    exit 0
fi
verify_release
export PATH="$crm/.runtime/node/bin:$PATH"
if [[ "$action" = owner ]]; then
    exec node "$here/first-login.mjs" owner
fi
cd "$source_dir"
py=$(/usr/bin/python3 -c 'from pm.environments import project_python; from pathlib import Path; print(project_python(Path.cwd()))')
"$py" -B - "$ip" <<'PY'
from pathlib import Path
from ruamel.yaml import YAML
import sys
cfg=YAML(typ="safe").load((Path.home()/".hermes/config.yaml").read_text())
site=cfg.get("webapp",{})
auth=cfg.get("dashboard",{}).get("basic_auth",{})
if not (site.get("enabled") and site.get("host")=="127.0.0.1" and site.get("port")==9120 and site.get("public_url")==f"https://{sys.argv[1]}:8443"):
    raise SystemExit("Проверьте внутренний порт и внешний адрес Hermes.")
if not all(auth.get(k) for k in ("username","password_hash","secret")):
    raise SystemExit("Сначала задайте пароль через hermes webapp password.")
PY
cd "$crm"
node --input-type=module - "$ip" <<'JS'
import {readFileSync} from 'node:fs';
const r=await fetch('http://127.0.0.1:8770/api/state',{headers:{'x-seller-key':readFileSync('data/cli.key','utf8').trim()},redirect:'error',signal:AbortSignal.timeout(10000)});
if (!r.ok) throw Error('CRM не готова.');
const s=await r.json();
if(s.site!=='https://'+process.argv[2] || !s.users.some(u=>u.active && u.role==='owner')) throw Error('Проверьте адрес CRM и вход владельца.');
console.log('CRM · владелец настроен, моделей '+s.models.length+', автоответы '+(s.service.automation?'включены':'на паузе')+'.');
JS
cmp -s "$here/hermes-gateway.service" "$unit" || fail 'Проверьте пользовательскую службу Hermes.'
if [[ "$action" = start ]]; then
    systemctl --user enable --now hermes-gateway.service
    for n in {1..90}; do
        if [[ "$(curl -qs --noproxy '*' --max-time 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:9120/api/config || :)" = 401 ]]; then break; fi
        sleep 1
    done
fi
for service in hermes-gateway ai-seller;do
    systemctl --user is-active --quiet "$service"
    systemctl --user is-enabled --quiet "$service"
done
probe() {
    local status
    status=$(curl -qsS --noproxy '*' --max-time 12 -o /dev/null -w '%{http_code}' "$1")
    [[ "$status" = "$2" ]] || fail "Проверка $1. Ожидался HTTP $2, получен $status."
}
probe http://127.0.0.1:9120/api/config 401
probe http://127.0.0.1:8770/api/state 401
bash install.sh --check
hermes skills list | grep -w 'ai-seller' >/dev/null || fail 'Нет навыка ai-seller в этом профиле.'
if [[ "$action" = check ]]; then
    probe "https://$ip/" 200
    probe "https://$ip/api/state" 401
    probe "https://$ip/api/instance" 404
    probe "https://$ip:8443/login" 200
    probe "https://$ip:8443/api/config" 401
    echo 'Проверены HTTPS, обе службы, права входа и навык CRM. Для проверки WhatsApp используйте bash install.sh --check-whatsapp в каталоге CRM.'
else
    echo 'Внутренние проверки пройдены. Установите HTTPS и выполните check.'
fi
