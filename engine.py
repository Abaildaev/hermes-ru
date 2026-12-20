"""Связь отдельной панели с ядром Hermes и локальным шлюзом моделей."""
import asyncio
import json
import os
import uuid

import aiohttp
from aiohttp import web

from catalog import Problem, choose, incoming
from broker import Broker


class Engine:
    def __init__(self, store):
        self.store = store
        self.busy = False

    async def start(self):
        self.http = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(), trust_env=False)
        self.broker = Broker(self.http)
        self.runner = web.AppRunner(self.broker.app(), access_log=None)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", 0).start()
        self.port = self.runner.addresses[0][1]
        path = os.environ.get("RU_CORE_SOCKET", "/run/hermesru-core/worker.sock")
        self.core = aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=path),
                                         timeout=aiohttp.ClientTimeout(total=265))

    async def close(self):
        await self.core.close()
        await self.runner.cleanup()
        await self.http.close()

    async def talk(self, data, channel="web"):
        if self.busy:
            raise Problem("Hermes ещё выполняет задание. Подождите немного.")
        model = choose(data.get("model"))
        key = self.store.key(model.provider)
        if not key:
            raise Problem("Сначала добавьте ключ выбранного провайдера в настройках.")
        text, photo = incoming(data, model)
        uid = data.get("id")
        history = []
        if uid:
            if not isinstance(uid, str):
                raise Problem("Неизвестный диалог.")
            row = self.store.chat(uid, channel)
            if choose(row["model"]).provider != model.provider:
                raise Problem("Для перехода к другому провайдеру начните новый чат.")
            history = json.loads(row["history"])
            for m in history:
                if isinstance(m.get("content"), list) and (photo or not model.vision):
                    m["content"] = "\n".join(p.get("text","") for p in m["content"] if p.get("type")=="text") or "Фото"
        else:
            uid = uuid.uuid4().hex
        ticket = self.broker.grant(model, key)
        job = dict(model=model.id, id=uid, text=text, image=photo, history=history,
                   ticket=ticket, port=self.port, tools=self.store.get("tools") == "yes")
        self.busy = True
        try:
            async with self.core.post("http://worker/turn", json=job) as res:
                if res.status != 200:
                    raise Problem("Не удалось выполнить запрос в Hermes. Попробуйте ещё раз.")
                result = await res.json()
            route = self.broker.active[ticket]
            if route.error:
                raise Problem(route.error)
            if result.get("failed") or not route.calls:
                raise Problem("Модель не вернула ответ. Проверьте ключ и доступ к модели.")
            self.store.save(uid, channel, model, text, photo, result)
            return {"id":uid, "reply":result["reply"]}
        except (asyncio.TimeoutError, aiohttp.ClientError):
            raise Problem("Нет ответа от ядра Hermes. Повторите запрос чуть позже.") from None
        finally:
            self.broker.revoke(ticket)
            self.busy = False
