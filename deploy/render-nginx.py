#!/usr/bin/env python3
"""Генерирует виртуальные хосты в пустой папке, без изменения nginx."""
from hashlib import sha256
from ipaddress import IPv4Address
from pathlib import Path
import re
import sys

if len(sys.argv) != 4:
    raise SystemExit("Укажите IPv4, полный путь HERMES_HOME и новую папку.")
ip = str(IPv4Address(sys.argv[1]))
home = sys.argv[2]
if not re.fullmatch(r"/home/[a-z_][a-z0-9_-]*/\.hermes", home):
    raise SystemExit("Ожидается /home/ИМЯ/.hermes без ссылок.")
suffix = sha256(home.encode()).hexdigest()[:16]
out = Path(sys.argv[3])
out.mkdir(mode=0o700, exist_ok=False)
for fname in ("recruiter", "recruiter-hermes"):
    template = Path(__file__).with_name(fname+".conf.in").read_text()
    data = (template.replace("@IP@", ip)
                    .replace("@CERT@", "/etc/letsencrypt/live/recruiter-vps")
                    .replace("@GATEWAY@", suffix))
    (out/fname).write_text(data)
    if fname == "recruiter":
        bootstrap = data[data.index("server {"):data.index("server {\n    listen "+ip+":443")]
        (out/"acme-http").write_text(bootstrap.replace("return 308 https://"+ip+"$request_uri;", "return 404;"))
