"""Панель одного владельца. Единственный вход в продакшене через защищённый сокет nginx."""
import base64
import os
from pathlib import Path

from aiohttp import web

from catalog import ENDPOINTS, PUBLIC, Problem, choose, secret
from engine import Engine
from storage import Store
from telegram_link import Telegram

WEB = Path(__file__).resolve().parent / "web"
SECURE = {
    "Cache-Control":"no-store",
    "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer",
    "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


def create_app(folder, origin):
    store = Store(folder)
    engine = Engine(store)
    tg = Telegram(engine)

    @web.middleware
    async def guard(request, handler):
        if request.method not in ("GET", "HEAD"):
            if (request.headers.get("Origin") != origin or request.headers.get("X-Hermes-RU") != "1"
                    or request.content_type != "application/json"):
                return web.json_response({"error":"Откройте панель заново."},status=403,headers=SECURE)
        try:
            if request.method == "POST":
                request["data"] = await request.json()
                if not isinstance(request["data"], dict):
                    raise Problem("Неверный запрос.")
            result = await handler(request)
        except Problem as e:
            result = web.json_response({"error":str(e)},status=400)
        except web.HTTPRequestEntityTooLarge:
            result = web.json_response({"error":"Уменьшите фото до 8 МБ."},status=413)
        except (ValueError, TypeError, KeyError):
            result = web.json_response({"error":"Проверьте введённые данные."},status=400)
        except web.HTTPException as e:
            result = web.json_response({"error":"Такой страницы нет."},status=e.status)
        except Exception:
            result = web.json_response({"error":"Не удалось выполнить операцию. Попробуйте снова."},status=500)
        result.headers.update(SECURE)
        return result

    async def start(_):
        await engine.start()
        tg.run()
        yield
        await tg.stop()
        await engine.close()
        store.db.close()

    def state():
        return dict(models=PUBLIC, selected=store.default("web").id, chats=store.chats(),
                    keys={p:bool(store.key(p)) for p in ENDPOINTS}, tools=store.get("tools")=="yes",
                    busy=engine.busy, telegram=tg.status(), version="1.0.8")

    async def index(request):
        name = {"/":"index.html", "/app.css":"app.css", "/app.js":"app.js", "/mark.svg":"mark.svg"}[request.path]
        return web.FileResponse(WEB/name)

    async def summary(request):
        return web.json_response(state())

    async def settings(request):
        if engine.busy:
            raise Problem("Дождитесь завершения задания.")
        data = request["data"]
        action = data.get("action")
        if action == "key":
            p = data["provider"]
            value = secret(p, data["key"])
            values = {"key_"+p:value}
            if not store.key(store.default("web").provider):
                values["model_web"] = next(m["id"] for m in PUBLIC if m["provider"]==p)
            store.update(values)
        elif action == "remove" and data["provider"] in ENDPOINTS:
            store.update({"key_"+data["provider"]:""})
        elif action == "tools" and type(data.get("enabled")) is bool:
            store.update({"tools":"yes" if data["enabled"] else "no"})
        elif action == "model":
            store.update({"model_web":choose(data["model"]).id})
        elif action == "telegram":
            await tg.connect(data)
        elif action == "disconnect":
            await tg.disconnect()
        else:
            raise Problem("Неизвестная настройка.")
        return web.json_response(state())

    async def history(request):
        return web.json_response(store.history(request.match_info["uid"]))

    async def image(request):
        url = store.image(int(request.match_info["n"]))
        if not url:
            raise web.HTTPNotFound()
        kind, encoded = url.split(",",1)
        return web.Response(body=base64.b64decode(encoded),content_type=kind[5:].split(";")[0],
                            headers={"Cross-Origin-Resource-Policy":"same-origin"})

    async def delete(request):
        if engine.busy:
            raise Problem("Подождите, пока Hermes ответит.")
        store.delete(request["data"]["id"])
        return web.json_response(state())

    async def send(request):
        result = await engine.talk(request["data"])
        return web.json_response({"id":result["id"],"state":state()})

    app = web.Application(middlewares=[guard],client_max_size=12*1024*1024)
    app.cleanup_ctx.append(start)
    app.add_routes([web.get(p,index) for p in ("/","/app.css","/app.js","/mark.svg")])
    app.add_routes([web.get("/api/state",summary),web.get("/api/chats/{uid}",history),
                    web.get("/api/photo/{n}",image),web.post("/api/settings",settings),
                    web.post("/api/delete",delete),web.post("/api/send",send)])
    return app


if __name__ == "__main__":
    os.umask(0o077)
    panel = create_app(os.environ.get("RU_DATA","/var/lib/hermesru"), os.environ["RU_ORIGIN"])
    os.umask(0o007)
    web.run_app(panel, path=os.environ.get("RU_SOCKET","/run/hermesru/panel.sock"), access_log=None, print=None)
