# Установка двух приложений на чистый VPS

Инструкция для администратора или Codex с доступом к терминалу владельца. Используйте закреплённый коммит Hermes RU из документа владельца. Понадобятся публичный IPv4 на интерфейсе Ubuntu 24.04 amd64, постоянный диск и доступ к пользовательскому systemd. Введите `IP` как переменную Bash из согласованного задания. Не подставляйте адрес стороннего сервера.

## 1. Проверка машины

Сверьте ключ хоста SSH с консолью провайдера. Проверьте IPv4, ОС, архитектуру, время, место на диске, память, исходящий HTTPS, состояние nginx и процессы на портах 80, 443, 8443, 8770 и 9120. Проверьте службы и каталоги CRM, Hermes и прежние профили. Сохраните закрытую копию настроек, которые потребуется изменить. При существующей установке не удаляйте данные и не останавливайте другие службы. Уточните у владельца план замены. Эта инструкция предназначена для чистой установки. При прерывании сначала сверьте, какие шаги уже выполнены, и продолжите с места остановки по коду `deploy/pair.sh`.

Проверьте состав устанавливаемых пакетов. Для нового VPS выполните административные команды в Bash с правами root. Подготовьте учётную запись `recruiter` без sudo. Если пользователь уже существует, проверьте владельца каталога и назначение учётной записи. В примерах переменная `IP` уже задана владельцем и сверена с интерфейсом.

```bash
set -euo pipefail
umask 077
test -n "$IP"
test "$(dpkg --print-architecture)" = amd64
ip -4 -o addr show | awk '{split($4,a,"/");print a[1]}' | grep -Fx "$IP"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install --no-remove --no-install-recommends -y ca-certificates curl git tar gzip xz-utils unzip gpg gpg-agent python3 python3-venv dbus-user-session libxtst6 libatomic1 build-essential nginx
H=/home/recruiter
if ! id recruiter >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash recruiter
    chmod 700 "$H"
fi
uid=$(id -u recruiter)
test "$(stat -c %u "$H")" = "$uid"
loginctl enable-linger recruiter
systemctl start "user@$uid.service"
test -S "/run/user/$uid/bus"
asapp() {
    (cd "$H" && runuser -u recruiter -- env -i USER=recruiter LOGNAME=recruiter LANG=C.UTF-8 SHELL=/bin/bash HOME="$H" XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" PATH="$H/.local/bin:/usr/local/bin:/usr/bin:/bin" "$@")
}
```

Повторно определите переменные и функцию, если меняете SSH-сеанс. Не сохраняйте пароли в командах или истории. В системных каталогах размещайте только проверенные копии файлов, которыми владеет root. Не запускайте от root изменяемые пользователем скрипты.

## 2. Установка

Установите `RU_COMMIT` равным полному 40-значному SHA из личного документа. Сверьте полученный каталог с копией на устройстве владельца. Прочитайте скрипты до запуска. При уже выполненном клонировании пропустите `clone` и проверьте контрольные суммы.

```bash
test -n "$RU_COMMIT"
R="$H/hermes-ru"
PAIR="$R/deploy/pair.sh"
asapp git clone --single-branch --branch main https://github.com/Abaildaev/hermes-ru.git "$R"
asapp git -C "$R" checkout --detach "$RU_COMMIT"
test "$(asapp git -C "$R" rev-parse HEAD)" = "$RU_COMMIT"
asapp git -C "$R" diff --exit-code HEAD
asapp bash "$PAIR" prepare "$IP"
test "$(asapp git -C "$H/ai-recruiter" rev-parse HEAD)" = f65f7e585d78e11fe9a7a87bddf728be7052aa45
asapp hermes --version
asapp hermes pm doctor
```

Дождитесь загрузки окружения, сборки Webapp и проверки базовых компонентов. Необязательные локальные модели и ускорители GPU для облачных моделей не нужны. В скрипте закреплены исходный [Hermes Agent 1.0.8](https://github.com/NousResearch/hermes-agent/tree/a6a705983d77be85fa50121eb5f7768f4f6c321d) и [CRM](https://github.com/Abaildaev/ai-recruiter/tree/f65f7e585d78e11fe9a7a87bddf728be7052aa45). Установка создаёт штатный профиль агента и подключает навык `ai-seller`. CRM слушает 127.0.0.1:8770. Второй прокси и вторая CRM не нужны.

## 3. Два пароля

До внешнего доступа создайте в защищённом хранилище устройства владельца два независимых случайных пароля длиной от 24 символов. Проверьте возможность чтения. При отсутствии хранилища организуйте для владельца ввод в скрытых полях. Не помещайте пароли в аргументы процессов, переменные окружения, сообщения, исходные файлы, вывод команд или логи.

Выполните две команды ниже **раздельно**. Передайте каждой свой пароль через stdin из локального менеджера паролей по установленному SSH без псевдотерминала. Отключите трассировку. Сценарий и пароль не могут делить один stdin. Для отдельного подключения передайте саму команду и определения функции как удалённую команду SSH. Не печатайте секреты и не вставляйте их в открытую командную строку. Повторная команда пароля Hermes заменит действующий пароль, поэтому сначала убедитесь в отсутствии настроенного входа.

```bash
asapp hermes webapp password --username hermes --password-stdin
asapp bash "$PAIR" owner "$IP"
```

Для владельца CRM `owner` второй скрипт сам создаёт одноразовое приглашение, использует его локально и закрывает сессию установки. При существующем владельце скрипт останавливается. После инициализации обоих входов выполните `asapp bash "$PAIR" start "$IP"`. Проверьте привязку `127.0.0.1:9120` и `127.0.0.1:8770`. Не открывайте эти порты наружу.

## 4. WhatsApp

Если подходящего Chrome или Chromium нет, проверьте и установите подписанный пакет Google. Перед запуском сверьте скрипт с коммитом и прочитайте копию root. Проверку QR запускайте от пользователя CRM.

```bash
work=$(mktemp -d /root/recruiter-install.XXXXXXXX)
install -m700 "$H/ai-recruiter/install-whatsapp-chrome.sh" "$work/chrome.sh"
echo "9b77c2adde611e9d0d170b6ac710693b0718efd970f7ca254e6f99522e0aeca0  $work/chrome.sh" | sha256sum -c -
bash "$work/chrome.sh"
asapp bash "$H/ai-recruiter/install.sh" --check-whatsapp
```

Ожидаются два получения QR в отдельном временном профиле, без показа самого кода. Не выключайте защиту Chrome. Телефон связывает владелец в CRM. Оставьте автоответы на паузе. Не подключайте чужие ключи, базы и каналы. Для будущего личного бота Hermes ограничьте доступ ID владельца. У CRM и Hermes должны быть отдельные Telegram-боты.

## 5. Публичный HTTPS

Оставьте доступ администратора по SSH. Для IP нужны порты 80, 443 и 8443 в панели провайдера и на хосте. Не заменяйте сетевые правила сервера целиком. Создайте конфигурации nginx, проверьте их содержимое, пути и отсутствие конфликтов с действующими сайтами. Файлы внутри `$H` генерируйте только от пользователя служб.

```bash
out="$H/nginx-prepared"
asapp python3 "$R/deploy/render-nginx.py" "$IP" "$H/.hermes" "$out"
```

Ниже пример для чистой системы. Обеспечьте доступ nginx к пути проверки ACME. Для выпуска сертификата временно включите только файл `acme-http`. Стандартную конфигурацию nginx допускается оставить, если она не перехватывает запросы по нужному IP. Не перезаписывайте файлы чужих сайтов. При изменении существующих настроек сначала сделайте резервную копию.

```bash
ng=/etc/nginx/sites-enabled
test ! -e "$ng/recruiter"
test ! -e "$ng/recruiter-hermes"
install -d -m755 /var/www/recruiter-acme /var/www/recruiter-acme/.well-known /var/www/recruiter-acme/.well-known/acme-challenge
install -o root -g root -m644 "$out/acme-http" "$ng/recruiter"
nginx -t
systemctl enable --now nginx
systemctl reload nginx
```

Проверьте снаружи получение своего временного файла по HTTP в `/.well-known/acme-challenge/` и удалите только его. Получите согласие владельца с условиями Let's Encrypt при регистрации нового аккаунта. Используйте выбранный владельцем способ уведомлений. Для Certbot подходит отдельное окружение `/opt/certbot`. Если оно уже есть, сначала проверьте его состояние и поддержку IP-сертификатов. [Инструкция Let's Encrypt](https://letsencrypt.org/2026/03/11/shorter-certs-certbot).

```bash
python3 -m venv /opt/certbot
/opt/certbot/bin/pip install certbot==5.12.1
/opt/certbot/bin/certbot certonly --cert-name recruiter-vps --webroot --webroot-path /var/www/recruiter-acme --preferred-profile shortlived --ip-address "$IP"
```

Проверьте сертификат и ключ под `/etc/letsencrypt/live/recruiter-vps/`. Вместо временной HTTP-конфигурации поставьте два проверенных файла. Сохраните фильтрацию cookie и заголовков, проверку имени хоста, маршрут ACME, сжатие, WebSocket и блокировку служебных адресов.

```bash
install -o root -g root -m644 "$out/recruiter" "$ng/recruiter"
install -o root -g root -m644 "$out/recruiter-hermes" "$ng/recruiter-hermes"
nginx -t
systemctl reload nginx
```

Из проверенной версии `deploy` установите системный таймер и скрипт перечитывания сертификата. Действующий эквивалентный механизм не дублируйте. Сначала сверьте с локальной копией текст всех трёх файлов, которые получат права root.

```bash
install -m644 "$R"/deploy/recruiter-renew.{service,timer} /etc/systemd/system/
install -Dm755 "$R/deploy/recruiter-nginx" /etc/letsencrypt/renewal-hooks/deploy/recruiter-nginx
systemctl daemon-reload
systemctl enable --now recruiter-renew.timer
systemctl list-timers recruiter-renew.timer
/opt/certbot/bin/certbot renew --cert-name recruiter-vps --dry-run --no-random-sleep-on-renew --run-deploy-hooks
```

Проверка продления и работы nginx обязательна для постоянного адреса по IP. Не обходите проверку TLS при приёмке.

## 6. Передача

Оставьте название компании пустым, если владелец его не указал. Без названия можно обучать бота и работать с откликами. При ответе и напоминании бот учитывает до 80 последних сообщений конкретного человека. Для голосовых с моделями OpenUncensored владелец по желанию вводит отдельный ключ Groq в CRM в разделе «Настройки → Голосовые». Groq расшифровывает аудио, а ответ готовит выбранная модель. У прямого DeepSeek своя обработка голосовых. Не копируйте ключи из Hermes, чатов и снимков экрана.

Суммы за диалог в CRM и Hermes видны в самих чатах. Знак ≈ означает оценку, а пропуск суммы означает отсутствие данных. Кэш зависит от того, что вернул провайдер. Проверьте в интерфейсе владельца, что в «Настройки → Время» доступны 24 варианта часового пояса и «Напоминать круглосуточно». Сохраните исходный график, пока владелец не выберет другой. Статистика в «Настройки → Подключения» и под ответами начинает заполняться при работе с моделью. Показывайте её только владельцу. Для проверки чистой установки платные вызовы не нужны.

Проверьте обе новые службы до перезапуска и после него. Не перезапускайте действующие приложения с активными диалогами без согласования.

```bash
asapp bash "$PAIR" check "$IP"
asapp systemctl --user restart ai-seller hermes-gateway
```

Дождитесь готовности обоих внутренних портов к HTTP-запросам. Повторите `asapp bash "$PAIR" check "$IP"` и проверьте `loginctl show-user recruiter -p Linger`. Команда `check` сверяет код, привязку, владельца, службы, защищённые страницы и наличие навыка. Дополнительно с устройства владельца проверьте обе ссылки, действительность сертификата и вход в браузере с новыми паролями. В CRM доступны пять моделей и настройка рассуждений, в Hermes при первом входе — OpenUncensored и прямой DeepSeek. Не вводите платные ключи от имени владельца и не отправляйте сообщения третьим лицам. Убедитесь, что в чистой CRM пустая база, автоответы выключены, мессенджеры отвязаны. Удалите только созданные временные файлы и закройте временный административный сеанс. Передайте владельцу адреса, логины и способ получить пароли в защищённом хранилище. Перечислите, что проверено, и укажите оставшиеся ручные подключения.
