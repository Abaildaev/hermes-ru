"""Проверка настоящего AIAgent в пустом профиле. Запросы обоих провайдеров перехватываются до выхода в сеть."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

# Нельзя прочитать ключи или историю реального профиля при вызове теста.
home = tempfile.TemporaryDirectory(prefix="hermes-ru-test-")
os.environ.clear()
os.environ.update(HOME=home.name, HERMES_HOME=home.name+"/.hermes",
                  PATH=str(Path(sys.executable).parent)+":/usr/local/bin:/usr/bin:/bin", LANG="C.UTF-8",
                  OPENUNCENSORED_API_KEY="ou-mock-provider-00000", DEEPSEEK_API_KEY="sk-mock-provider-00000")
root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(root))
os.chdir(home.name)
def offline(name, args):
    if name in ("socket.connect", "socket.getaddrinfo"):
        raise OSError("Сеть отключена на время проверки")
sys.addaudithook(offline)

import httpx
from hermes_cli.ru_catalog import MODELS
from hermes_cli.model_switch import switch_model
from run_agent import AIAgent
from agent.models_dev import get_model_capabilities

assert Path(sys.modules['run_agent'].__file__).resolve().parent == root
for index, name in enumerate(MODELS["openuncensored"]):
    caps = get_model_capabilities("openuncensored",name)
    assert caps and caps.supports_tools and caps.supports_reasoning
    assert bool(caps.supports_vision) == (index == 0)
    assert caps.context_window == (262144 if index == 2 else 1048576)

trace = []
image = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
def completion(handle, request):
    if request.method != "POST" or not request.url.path.endswith("/chat/completions"):
        return httpx.Response(404, json={})
    body = json.loads(request.read())
    trace.append((str(request.url), request.headers.get("Authorization"), body))
    item = {"role":"assistant","content":"Проверка пройдена."}
    data = dict(id="chatcmpl-test",model=body["model"],created=1790000000,
                usage={"prompt_tokens":200,"completion_tokens":20,"total_tokens":220})
    if body.get("stream"):
        data.update(object="chat.completion.chunk", choices=[dict(index=0,delta=item,finish_reason="stop")])
        return httpx.Response(200,text="data: "+json.dumps(data)+"\n\ndata: [DONE]\n\n",
                              headers={"content-type":"text/event-stream"})
    return httpx.Response(200,json=dict(data,object="chat.completion",choices=[dict(index=0,message=item,finish_reason="stop")]))

def switch(provider, model):
    return switch_model(raw_input=model,current_provider='openuncensored',
                        current_model=MODELS['openuncensored'][0],is_global=True,explicit_provider=provider)

with patch.object(httpx.HTTPTransport, "handle_request", completion):
    assert not switch("deepseek", MODELS["openuncensored"][0]).success
    assert not switch("openuncensored", "unknown").success
    assert not switch("openai", "gpt-4o").success
    for provider, ids in MODELS.items():
        for number, mid in enumerate(ids):
            result = switch(provider, mid)
            assert result.success, result.error_message
            assert result.target_provider == provider and result.new_model == mid
            key = os.environ[provider.upper()+"_API_KEY"]
            assert result.api_key == key
            vision = number == 0
            effort = ("low", "high", "max", "low")[number]
            agent = AIAgent(
                model=mid, provider=provider, api_mode="chat_completions",
                api_key=key, base_url=result.base_url, max_iterations=3, quiet_mode=True,
                enabled_toolsets=["memory","skills","todo","terminal","file"],
                skip_context_files=True, skip_background_review=True, run_budget_seconds=20,
                cwd=home.name, fallback_model=None,
                reasoning_config={"effort":effort, "enabled":True},
            )
            try:
                trace.clear()
                content = "Проверка модели"
                if vision:
                    content = [{"type":"text","text":content},{"type":"image_url","image_url":{"url":image}}]
                answer = agent.run_conversation(content, conversation_history=[])
                assert answer.get("final_response") == "Проверка пройдена.", str(answer.get("final_response"))[:120]
                url, auth, sent = trace[0]
                assert url == f"https://api.{provider}.com/v1/chat/completions", url
                assert auth == "Bearer "+key
                assert sent["model"] == mid and "-mock-provider-" not in json.dumps(sent)
                assert sent["tools"]
                names = [tool["function"]["name"] for tool in sent["tools"]]
                assert "terminal" in names and any("skill" in name for name in names)
                assert (image in json.dumps(sent)) == vision
                assert sent.get("reasoning_effort") == effort, (sent.get("reasoning_effort"), effort)
                print("OK", provider,mid,effort,len(sent["tools"]),"tools",flush=True)
            finally:
                agent.close()
