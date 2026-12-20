"""Получает задания панели по закрытому сокету. Ключей провайдеров здесь нет."""
import asyncio
import json
import os
from pathlib import Path
import signal
import sys

from aiohttp import web

from catalog import choose, incoming

SOCKET = Path(os.environ.get("RU_CORE_SOCKET", "/run/hermesru-core/worker.sock"))
ROOT = Path(__file__).resolve().parent
lock = asyncio.Lock()


async def turn(request):
    if lock.locked():
        raise web.HTTPConflict()
    async with lock:
        data = await request.read()
        args = json.loads(data)
        incoming(args, choose(args["model"]))
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-EBs", str(ROOT / "core.py"), cwd=ROOT,
            env={"RU_STORE":os.environ.get("RU_STORE", "/var/lib/hermesru-core"),
                 "PATH":"/usr/local/bin:/usr/bin:/bin", "LANG":"C.UTF-8"},
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        try:
            output, _ = await asyncio.wait_for(proc.communicate(data), 255)
            if proc.returncode or not output:
                raise web.HTTPBadGateway()
            return web.Response(body=output, content_type="application/json")
        finally:
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await proc.wait()


def serve():
    os.umask(0o007)
    app = web.Application(client_max_size=48 * 1024 * 1024)
    app.router.add_post("/turn", turn)
    web.run_app(app, path=str(SOCKET), access_log=None, print=None, handler_cancellation=True)


if __name__ == "__main__":
    serve()
