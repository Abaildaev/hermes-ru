"""Ключи есть только у панели. Ядро получает временный пропуск для одной модели."""
import asyncio
from dataclasses import dataclass
import secrets
import aiohttp
from aiohttp import web

from catalog import ENDPOINTS, MODELS, Model, Problem, picture


@dataclass
class Ticket:
    model: Model
    key: str
    calls: int = 0
    error: str = ""


ERRORS = {
    400: "Модель не приняла запрос. Попробуйте новый чат или уберите вложение.",
    401: "Провайдер не принял ключ. Проверьте его в настройках.",
    402: "У провайдера закончились средства. Пополните баланс или выберите другую модель.",
    403: "Провайдер ограничил доступ к этой модели.",
    404: "Модель недоступна у поставщика.",
    413: "Провайдер не принял файл такого размера.",
    429: "Провайдер временно ограничил число запросов. Повторите чуть позже.",
}


class Broker:
    def __init__(self, http):
        self.http = http
        self.active = {}

    def app(self):
        app = web.Application(client_max_size=40 * 1024 * 1024)
        app.router.add_get("/v1/models", self.models)
        app.router.add_post("/v1/chat/completions", self.complete)
        return app

    def grant(self, model, key):
        token = "turn-" + secrets.token_urlsafe(40)
        self.active[token] = Ticket(model, key)
        return token

    def revoke(self, token):
        self.active.pop(token, None)

    @staticmethod
    async def models(request):
        return web.json_response({"object":"list","data":[
            {"id":m.id,"object":"model","context_length":m.context} for m in MODELS.values()]})

    async def complete(self, request):
        bearer = request.headers.get("Authorization", "")
        ticket = self.active.get(bearer[7:]) if bearer.startswith("Bearer ") else None
        if not ticket:
            raise web.HTTPUnauthorized()
        body = await request.json()
        model = ticket.model
        if not isinstance(body, dict) or body.get("model") != model.id:
            raise web.HTTPForbidden()
        if ticket.calls >= 15:
            raise web.HTTPTooManyRequests()
        if not isinstance(body.get("messages"), list):
            raise web.HTTPBadRequest()
        # Пользователь не может сменить URL, ключ, модель или добавить запасной маршрут.
        outgoing = {k:body[k] for k in (
            "model", "messages", "max_tokens", "tools", "tool_choice",
            "stream", "stream_options", "temperature", "top_p", "stop"
        ) if k in body}
        for message in outgoing["messages"]:
            content = message.get("content")
            if isinstance(content, list):
                for part in content:
                    if part.get("type") == "image_url":
                        try:
                            picture(part["image_url"]["url"], model)
                        except (KeyError, Problem, TypeError):
                            raise web.HTTPBadRequest()
                    elif part.get("type") != "text":
                        raise web.HTTPBadRequest()
        if model.provider == "ds":
            outgoing["thinking"] = {"type":"disabled"}
        ticket.calls += 1
        try:
            async with self.http.post(
                ENDPOINTS[model.provider], json=outgoing, allow_redirects=False,
                headers={"Authorization":"Bearer " + ticket.key},
                timeout=aiohttp.ClientTimeout(total=175, connect=12)
            ) as src:
                if src.status != 200:
                    ticket.error = ERRORS.get(src.status, "Провайдер временно недоступен. Попробуйте позже.")
                    return web.json_response({"error":{"message":"provider error"}}, status=src.status if src.status >= 400 else 502)
                ticket.error = ""
                dest = web.StreamResponse(headers={"Content-Type":src.headers.get("Content-Type","application/json")})
                await dest.prepare(request)
                async for chunk in src.content.iter_any():
                    await dest.write(chunk)
                await dest.write_eof()
                return dest
        except (aiohttp.ClientError, asyncio.TimeoutError):
            ticket.error = "Нет связи с провайдером. Повторите запрос."
            raise web.HTTPBadGateway()
