import asyncio
import json

import httpx
import pytest

from twiggy import llm


def test_streaming_native_tool_and_usage(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY","test-secret")
    original = httpx.AsyncClient
    def handler(request):
        assert request.headers["authorization"]=="Bearer test-secret"
        body=json.loads(request.content)
        assert body["tools"][0]["function"]["name"]=="view_cart"
        events=[
            {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"view_cart","arguments":"{"}}]}}]},
            {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"}"}}]},"finish_reason":"tool_calls"}]},
            {"choices":[],"usage":{"prompt_tokens":100,"completion_tokens":10,"total_tokens":110}},
        ]
        content="".join("data: "+json.dumps(e)+"\n\n" for e in events)+"data: [DONE]\n\n"
        return httpx.Response(200,text=content)
    monkeypatch.setattr(llm.httpx,"AsyncClient",lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
    async def run():
        usage={}
        chunks=[x async for x in llm.generate("test",usage,{"view_cart":{"type":"object","properties":{}}})]
        assert json.loads("".join(chunks))=={"tool":"view_cart","args":{}}
        assert usage["totalTokens"]==110
    asyncio.run(run())


def test_provider_secret_not_exposed(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY","test-secret")
    original=httpx.AsyncClient
    monkeypatch.setattr(llm.httpx,"AsyncClient",lambda **kwargs:original(transport=httpx.MockTransport(
        lambda request:httpx.Response(401,text="sensitive provider body test-secret")),**kwargs))
    async def run():
        with pytest.raises(RuntimeError,match="HTTP 401") as error:
            _=[x async for x in llm.generate("test",{}, {})]
        assert "test-secret" not in str(error.value)
    asyncio.run(run())


def test_public_host_chat_persistence_and_readiness(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from twiggy.app import create_app
    from twiggy.seed import seed
    from twiggy import agent
    monkeypatch.setenv("TWIGGY_PUBLIC_URL","https://twiggy.example.test")
    monkeypatch.setenv("LLM_API_KEY","test-secret")
    async def fake(prompt,usage,schemas):
        yield "SAY "
        yield "What cuisine would you like?"
    monkeypatch.setattr(agent,"generate",fake)
    path=str(tmp_path/"test.sqlite3")
    app=create_app(path,simulator=False)
    seed(app.state.db)
    with TestClient(app,base_url="https://twiggy.example.test") as client:
        assert client.get("/ready").status_code==200
        token=client.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg"}).json()["token"]
        headers={"Authorization":"Bearer "+token}
        result=client.post("/api/chat",headers=headers,json={"message":"hello"})
        assert "What cuisine" in result.text
        assert "error" not in result.text
    app=create_app(path,simulator=False)
    with app.state.db.connect() as conn:
        row=conn.execute("SELECT history_json FROM conversations").fetchone()
        assert "hello" in row["history_json"]
    with TestClient(app) as client:
        monkeypatch.delenv("LLM_API_KEY")
        monkeypatch.delenv("OPENAI_API_KEY",raising=False)
        assert client.get("/ready").status_code==503

def test_text_deltas_and_incomplete_stream(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY","test-secret")
    original=httpx.AsyncClient
    def handler(request):
        chunks=[
            {"choices":[{"delta":{"content":"Hello "}}]},
            {"choices":[{"delta":{"content":"there"},"finish_reason":"stop"}]},
        ]
        body="".join("data: "+json.dumps(c)+chr(10)+chr(10) for c in chunks)
        return httpx.Response(200,text=body+"data: [DONE]"+chr(10)+chr(10))
    monkeypatch.setattr(llm.httpx,"AsyncClient",lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
    async def run():
        assert [x async for x in llm.generate("test",{}, {})]==["SAY ","Hello ","there"]
    asyncio.run(run())

def test_light_lunch_orders_and_previews(client, monkeypatch):
    from twiggy import agent
    calls = []
    async def fake(prompt, usage, schemas):
        calls.append(prompt)
        if len(calls) == 1:
            action = {"tool":"search_restaurants","args":{"query":"light lunch","constraints":{"diet":"jain"}}}
        elif len(calls) == 2:
            context = json.loads(prompt.split("Conversation and current turn in order: ",1)[1])
            dish = context[-1]["result"][0]["options"][0]
            action = {"tool":"add_to_cart","args":{"dish_id":dish["id"],"quantity":1}}
        else:
            action = {"tool":"preview_order","args":{}}
        yield json.dumps(action)
    monkeypatch.setattr(agent,"generate",fake)
    token=client.post("/api/eval/token",json={"city":"Mumbai","diet":"jain"}).json()["token"]
    headers={"Authorization":"Bearer "+token}
    result=client.post("/api/chat",headers=headers,json={"message":"get me a light jain lunch"})
    events=[json.loads(x) for x in result.text.splitlines()]
    assert not any("error" in e for e in events)
    assert next(e for e in events if e.get("calling")=="search_restaurants")["args"]["query"]=="idli"
    assert any(e.get("preview") for e in events)
    cart=client.get("/api/cart",headers=headers).json()
    assert len(cart["items"])==1 and cart["items"][0]["dish"]["jain_friendly"]


def test_preference_search_returns_verified_recommendations(client, monkeypatch):
    from twiggy import agent
    calls=[]
    async def fake(prompt,usage,schemas):
        calls.append(prompt)
        assert len(calls)==1
        yield json.dumps({"tool":"search_restaurants","args":{"constraints":{"diet":"jain","avoid_allergens":["gluten"]}}})
    monkeypatch.setattr(agent,"generate",fake)
    token=client.post("/api/eval/token",json={"city":"Chennai","diet":"jain","allergens":["gluten"]}).json()["token"]
    result=client.post("/api/chat",headers={"Authorization":"Bearer "+token},json={"message":"jain food, gluten free"})
    events=[json.loads(x) for x in result.text.splitlines()]
    assert not any("error" in e for e in events)
    text="".join(e.get("text","") for e in events)
    dishes=next(e["result"] for e in events if isinstance(e.get("result"),list))
    assert dishes[0]["options"][0]["name"] in text and "₹" in text


def test_search_normalization_preserves_named_food_and_constraints():
    from twiggy.agent import search_arguments
    args={"query":"paneer biryani","constraints":{"max_total":300,"avoid_allergens":["peanut"]}}
    assert search_arguments(args)==args
    assert search_arguments({"query":"light lunch","constraints":args["constraints"]})=={
        "query":"idli","constraints":args["constraints"]}


def test_generic_dessert_search_uses_cuisine_and_retains_constraints(client,headers,monkeypatch):
    from twiggy import agent
    calls=[]
    async def fake(prompt,usage,schemas):
        calls.append(prompt)
        if len(calls)==1:
            yield json.dumps({'tool':'search_restaurants','args':{'query':'dessert options','cuisine':'dessert','constraints':{'max_total':500}}})
        else:
            yield 'SAY Here are the matching dessert options. Which would you like?'
    monkeypatch.setattr(agent,'generate',fake)
    events=[json.loads(line) for line in client.post('/api/chat',headers=headers,json={'message':'Show me dessert options under ₹500.'}).text.splitlines()]
    args=next(e['args'] for e in events if e.get('calling')=='search_restaurants')
    assert args=={'query':None,'cuisine':'Desserts','constraints':{'max_total':500}}
    dishes=[d for e in events if isinstance(e.get('result'),list) for r in e['result'] for d in r['options']]
    assert dishes and all(any(n in d['name'] for n in ['Rasmalai','Gulab Jamun','Fruit Custard','Peanut Chikki','Chocolate Brownie']) for d in dishes)
    assert all(d['price'] <= 500 and d['veg_type']=='veg' for d in dishes)


def test_unavailable_exact_dish_cannot_be_broadened(client, headers, monkeypatch):
    from twiggy import agent
    async def fake(prompt, usage, schemas):
        # Reproduce the actual provider mistake: dropping "plain".
        yield json.dumps({"tool":"search_restaurants","args":{"query":"dosa"}})
    monkeypatch.setattr(agent, "generate", fake)
    response = client.post("/api/chat", headers=headers,
                           json={"message":"Order one plain dosa under ₹500"})
    events = [json.loads(line) for line in response.text.splitlines()]
    assert next(e for e in events if e.get("calling"))["args"]["query"] == "plain dosa"
    assert next(e for e in events if "result" in e)["result"] == []
    assert "couldn't find plain dosa" in response.text
    assert not client.get("/api/cart", headers=headers).json()["items"]


def test_exact_dish_guard_blocks_direct_wrong_add(client, headers, app, monkeypatch):
    from twiggy import agent
    with app.state.db.connect() as conn:
        dish = conn.execute("SELECT id FROM dishes WHERE name='Masala Dosa' LIMIT 1").fetchone()
    async def fake(prompt, usage, schemas):
        yield json.dumps({"tool":"add_to_cart","args":{"dish_id":dish["id"],"quantity":1}})
    monkeypatch.setattr(agent, "generate", fake)
    response = client.post("/api/chat", headers=headers, json={"message":"Order plain dosa"})
    assert "does not match plain dosa" in response.text
    assert not client.get("/api/cart", headers=headers).json()["items"]


def test_chat_tracking_reads_browser_checkout_without_model_history(client, headers, app, monkeypatch):
    from twiggy import agent
    from conftest import choose_dish
    async def forbidden(*args):
        raise AssertionError("Tracking must read persisted state, not guess through the model")
        yield
    monkeypatch.setattr(agent, "generate", forbidden)
    dish = choose_dish(app)
    assert client.post('/api/cart/items', headers=headers, json={'dish_id':dish['id']}).status_code == 200
    preview = client.post('/api/orders/preview', headers=headers).json()
    order = client.post('/api/orders', headers=headers, json={'confirmation_id':preview['confirmation_id'],'confirmed':True}).json()
    # No chat turn recorded placement, and checkout has emptied the cart.
    for message in ('track my order?', 'Where is my order?', 'order status please'):
        response = client.post('/api/chat', headers=headers, json={'message':message})
        events = [json.loads(line) for line in response.text.splitlines()]
        result = next(e['result'] for e in events if 'result' in e)
        assert result['order_id'] == order['order_id'] and result['status'] == 'PLACED'
        assert not any('error' in e for e in events)
    other = client.post('/api/eval/token', json={'city':'Bengaluru'}).json()['token']
    response = client.post('/api/chat', headers={'Authorization':'Bearer '+other}, json={'message':'Where is my order?'})
    assert 'no orders on this account' in response.text
    assert order['order_id'] not in response.text

def test_streamed_restaurant_name_uses_regular_spaces(client, monkeypatch):
    from twiggy import agent
    turns = []
    async def fake(prompt, usage, schemas):
        turns.append(prompt)
        if len(turns)==1:
            yield json.dumps({"tool":"search_restaurants","args":{"query":"Spice House 7"}})
        else:
            yield "SAY I cannot find Spice"
            yield " House"
            yield " 7."
            yield chr(10) + "Would you like another restaurant?"
    monkeypatch.setattr(agent,"generate",fake)
    token=client.post("/api/eval/token",json={"city":"Bengaluru","diet":"nonveg","allergens":["peanut"]}).json()["token"]
    response=client.post("/api/chat",headers={"Authorization":"Bearer "+token},json={"message":"order from Spice House 7, whatever they recommend"})
    events=[json.loads(x) for x in response.text.splitlines()]
    text="".join(e.get("text","") for e in events)
    assert "Spice House 7" in text
    assert " " not in text and " " not in text
    assert chr(10) + "Would you" in text
    assert not any("error" in e for e in events)
    assert not any("cart" in e or "preview" in e for e in events)
