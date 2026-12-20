#!/usr/bin/env bash
# Для отдельного сервера Ubuntu с nginx и сертификатом для IPv4.
set -euo pipefail
umask 022
cd "$(dirname "$0")/.."
ip="${1:?Нужен публичный IPv4}"
cert="${2:?Нужен каталог сертификата}"
[[ "$(id -u)" = 0 && "$ip" =~ ^[0-9]+(\.[0-9]+){3}$ && "$cert" =~ ^/[-./_a-zA-Z0-9]+$ ]]
[[ -s "$cert/fullchain.pem" && -s "$cert/privkey.pem" ]]
root=/opt/hermes-ru
install -d -m755 "$root" "$root/web" "$root/deploy"
for user in hermesru hermesru-core; do
    id "$user" >/dev/null 2>&1 || useradd --system --user-group --no-create-home --home-dir "/var/lib/$user" --shell /usr/sbin/nologin "$user"
done
if [[ ! -f "$root/hermes/run_agent.py" ]]; then
    [[ "$(git -C hermes rev-parse HEAD)" = a6a705983d77be85fa50121eb5f7768f4f6c321d ]]
    mkdir -p "$root/hermes"
    git -C hermes archive HEAD | tar -xf - -C "$root/hermes"
fi
if [[ ! -x "$root/runtime/env/bin/python" ]]; then
    install -d -m755 -o hermesru-core -g hermesru-core "$root/runtime"
    install -d -m700 -o hermesru-core -g hermesru-core /var/lib/hermesru-core
    (cd "$root/hermes"
    runuser -u hermesru-core -- env UV_PROJECT_ENVIRONMENT="$root/runtime/env" UV_PYTHON_INSTALL_DIR="$root/runtime/python" "$(command -v uv)" sync --frozen --no-dev --no-install-project --python 3.14)
    chown -R root:root "$root/runtime"
    chmod -R go-w,a+rX "$root/runtime"
fi
install -m644 *.py "$root/"
install -m644 web/* "$root/web/"
install -m644 deploy/*.service /etc/systemd/system/
printf 'RU_ORIGIN=https://%s:8444\n' "$ip" > /etc/hermesru.origin
if [[ ! -s /etc/nginx/hermesru.htpasswd ]]; then
    htpasswd -Bc /etc/nginx/hermesru.htpasswd hermes
fi
chown root:www-data /etc/nginx/hermesru.htpasswd
chmod 640 /etc/nginx/hermesru.htpasswd
sed -e "s/__IP__/$ip/g" -e "s|__CERT__|$cert|g" deploy/nginx.conf.in >/etc/nginx/sites-available/hermes-ru
ln -sfn /etc/nginx/sites-available/hermes-ru /etc/nginx/sites-enabled/hermes-ru
nginx -t
systemctl daemon-reload
systemctl enable hermesru-core hermesru
systemctl restart hermesru-core hermesru
systemctl reload nginx
