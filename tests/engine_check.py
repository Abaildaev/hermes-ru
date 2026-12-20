"""Изолированный прогон с реальным ядром Hermes. Оба провайдера заменены локальным HTTP."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from catalog import ENDPOINTS, OPTIONS, Problem
from engine import Engine
from storage import Store

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="


async def check(directory):
    path = str(Path(directory)/"core.sock")
    os.environ.update(RU_CORE_SOCKET=path, RU_STORE=directory)
    os.umask(0o077)
    store = Store(directory)
    store.update({"key_ou":"ou-test-1234567890","key_ds":"sk-test-9876543210","tools":"yes"})
    log = []
    fail = False

    async def mock(request):
        body = await request.json()
        log.append((request.path, request.headers.get("Authorization"),body))
        if fail:
            return web.json_response({"error":{"message":"ошибка теста"}}, status=401)
        item = {"role":"assistant","content":"Работает."}
        data = dict(id="chatcmpl-test",model=body["model"],created=1790000000,
                    usage={"prompt_tokens":200,"completion_tokens":20,"total_tokens":220})
        if body.get("stream"):
            data.update(object="chat.completion.chunk",choices=[dict(index=0,delta=item,finish_reason="stop")])
            return web.Response(text="data: "+json.dumps(data)+"\n\ndata: [DONE]\n\n",content_type="text/event-stream")
        return web.json_response(dict(data,object="chat.completion",choices=[dict(index=0,message=item,finish_reason="stop")]))

    app = web.Application()
    app.router.add_post("/{provider}", mock)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    for provider in ENDPOINTS:
        ENDPOINTS[provider] = f"http://127.0.0.1:{runner.addresses[0][1]}/{provider}"
    worker = await asyncio.create_subprocess_exec(sys.executable,"-Bs",str(ROOT/"worker.py"))
    engine = Engine(store)
    await engine.start()
    try:
        for _ in range(100):
            if Path(path).is_socket():
                break
            await asyncio.sleep(.1)
        previous = None
        for model in OPTIONS:
            data = {"model":model.id,"text":"Проверка "+model.label}
            if model.vision:
                data["image"] = PNG
            if model.provider == "ou":
                data["id"] = previous
            result = await engine.talk(data)
            assert result["reply"] == "Работает.",str(result)[:80]
            previous = result["id"]
            url, header, sent = log[-1]
            assert url == "/" + model.provider and sent["model"] == model.id
            assert header == "Bearer " + store.key(model.provider)
            assert sent["tools"] and not any(k in str(sent) for k in ["ou-test-", "sk-test-"])
            assert (PNG in json.dumps(sent,ensure_ascii=False)) == model.vision
            if model.provider == "ds":
                assert "Kimi" not in str(sent["messages"][-2:])
            print("OK",model.id,"tools",len(sent["tools"]),flush=True)
        assert len(log) == 5
        fail = True
        try:
            await engine.talk({"model": OPTIONS[0].id, "text":"Проверка ошибки"})
            raise AssertionError("ожидалась ошибка")
        except Problem as e:
            assert "ключ" in str(e),str(e)
        assert all(row[0]=="/ou" for row in log[5:])
        assert not engine.broker.active and len(store.chats()) == 2
        print("OK отказ без подмены провайдера",flush=True)
    finally:
        await engine.close()
        await runner.cleanup()
        worker.terminate()
        await worker.wait()
        store.db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        asyncio.run(check(temp))
