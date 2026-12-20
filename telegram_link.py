"""Личная переписка с отдельно подключённым ботом, без групп и рассылок."""
import asyncio
from contextlib import suppress
import re
import time
import aiohttp

from catalog import Problem, choose


class Telegram:
    def __init__(self, engine):
        self.engine = engine
        self.db = engine.store
        self.task = None
        self.warning = ""

    def status(self):
        return {"name":self.db.get("tg_name"), "model":self.db.default("telegram").id,
                "error":self.warning}

    async def call(self, method, token, **args):
        try:
            async with self.engine.http.post("https://api.telegram.org/bot"+token+"/"+method,
                                             json=args, allow_redirects=False,
                                             timeout=aiohttp.ClientTimeout(total=38)) as res:
                if res.status == 409:
                    raise Problem("Этот бот уже используется. Подключите отдельного бота.")
                if res.status != 200:
                    raise Problem("Telegram отклонил запрос. Проверьте токен и доступ.")
                data = await res.json()
                if not data.get("ok"):
                    raise Problem("Telegram не выполнил запрос.")
                return data["result"]
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise Problem("Нет связи с Telegram.") from None

    async def connect(self, data):
        owner = str(data.get("owner","")).strip()
        token = str(data.get("bot","")).strip()
        model = choose(data.get("model"))
        if not self.db.key(model.provider):
            raise Problem("Сначала сохраните ключ модели для бота.")
        if not re.fullmatch(r"[1-9]\d{3,15}",owner) or not re.fullmatch(r"\d{5,16}:[A-Za-z0-9_-]{25,80}",token):
            raise Problem("Введите токен бота и свой числовой ID пользователя Telegram.")
        user = await self.call("getMe",token)
        hook = await self.call("getWebhookInfo",token)
        if hook.get("url"):
            raise Problem("Бот подключён к другому сервису. Создайте отдельного бота.")
        await self.stop()
        self.db.update({"tg_token":token,"tg_owner":owner,"tg_name":user["username"],"model_telegram":model.id,
                        "tg_since":str(int(time.time())), "tg_offset":"1","tg_chat":""})
        self.run()

    def run(self):
        if self.db.get("tg_token"):
            self.task = asyncio.create_task(self.poll())

    async def stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None
        self.warning = ""

    async def disconnect(self):
        await self.stop()
        self.db.update({k:"" for k in ("tg_token","tg_owner","tg_name","tg_offset","tg_chat")})

    async def answer(self, text):
        if text in ("/start","/new"):
            self.db.update({"tg_chat":""})
            return "Новый чат с Hermes. Модель — " + self.db.default("telegram").label
        if text == "/model" or text.startswith("/model "):
            from catalog import OPTIONS
            index = text[7:].strip()
            if index in ("1","2","3","4","5"):
                m = OPTIONS[int(index)-1]
                if not self.db.key(m.provider):
                    return "Сохраните ключ этого провайдера в веб-панели."
                self.db.update({"tg_chat":"","model_telegram":m.id})
                return "Новый чат. Модель — " + m.label
            return "\n".join(f"/model {i} — {m.label}" for i,m in enumerate(OPTIONS,1))
        result = await self.engine.talk({"model":self.db.default("telegram").id,
                                         "id":self.db.get("tg_chat"),"text":text}, "telegram")
        return result["reply"]

    async def poll(self):
        token, owner = self.db.get("tg_token"), self.db.get("tg_owner")
        while True:
            try:
                offset = int(self.db.get("tg_offset","0"))
                rows = await self.call("getUpdates",token,offset=offset,timeout=25,allowed_updates=["message"])
                self.warning = ""
                for row in rows:
                    self.db.update({"tg_offset":str(row["update_id"]+1)})
                    msg = row.get("message",{})
                    if msg.get("date",0) < int(self.db.get("tg_since","0")) or msg.get("chat",{}).get("type") != "private":
                        continue
                    if str(msg["chat"]["id"]) != owner or str(msg.get("from",{}).get("id")) != owner:
                        continue
                    try:
                        answer = await self.answer(msg["text"]) if msg.get("text") else "Для фото откройте веб-панель Hermes."
                    except Problem as exc:
                        answer = str(exc)
                    for i in range(0,len(answer),3500):
                        await self.call("sendMessage",token,chat_id=owner,text=answer[i:i+3500])
            except Problem as exc:
                self.warning = str(exc)
                await asyncio.sleep(15)
