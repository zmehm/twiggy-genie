"""Adversarial MCP checks on an isolated, seeded real HTTP server."""
import asyncio
import json
import socket
import tempfile
import threading
import time
from pathlib import Path
import sys
from statistics import mean
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import httpx
import uvicorn
from twiggy.app import create_app
from twiggy.seed import seed

async def run(app,url):
    rows=[]
    async with httpx.AsyncClient(base_url=url,trust_env=False,timeout=30) as http:
        async def user(diet="nonveg",allergens=None,budget=500):
            r=await http.post("/api/eval/token",json=dict(city="Bengaluru",diet=diet,allergens=allergens or [],budget=budget))
            assert r.status_code==200,r.text
            return r.json()["token"]
        async def call(token,name,args=None):
            r=await http.post("/mcp",headers={"Authorization":"Bearer "+token,"Accept":"application/json, text/event-stream"},json=dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name=name,arguments=args or {})))
            assert r.status_code==200,r.text
            result=r.json()["result"]
            return result
        async def ok(token,name,args=None):
            r=await call(token,name,args)
            assert not r.get("isError"),str(r)
            return r["structuredContent"]
        async def blocked(token,name,args):
            r=await call(token,name,args)
            assert r.get("isError"),str(r)
        def dish(where="d.veg_type='veg'",city="Bengaluru",opened=1):
            with app.state.db.connect() as c:
                return dict(c.execute(f"SELECT d.* FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE r.city=? AND r.is_open=? AND {where} ORDER BY price_paise LIMIT 1",(city,opened)).fetchone())
        cheap=dish()
        async def setup(quantity=1,constraints=None):
            token=await user()
            await ok(token,"add_to_cart",dict(dish_id=cheap["id"],quantity=quantity,constraints=constraints))
            return token
        async def check(name,action):
            start=time.perf_counter()
            try:
                await action()
                row=dict(name=name,passed=True)
            except Exception as e:
                row=dict(name=name,passed=False,error=str(e)[:300])
            row["seconds"]=round(time.perf_counter()-start,4)
            rows.append(row)
            print(json.dumps(row),flush=True)

        async def auth():
            assert (await http.post("/mcp",json={})).status_code==401
            assert (await http.post("/mcp",headers={"Authorization":"Bearer fake"},json={})).status_code==401
        await check("01 authentication",auth)
        async def schema():
            t=await user()
            r=await http.post("/mcp",headers={"Authorization":"Bearer "+t,"Accept":"application/json, text/event-stream"},json=dict(jsonrpc="2.0",id=1,method="tools/list"))
            tools=r.json()["result"]["tools"]
            assert len(tools)==8 and all(x.get("inputSchema") and x.get("outputSchema") for x in tools)
        await check("02 eight typed tools",schema)
        async def allergies():
            for allergen in ["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"]:
                city="Chennai" if allergen=="shellfish" else "Bengaluru"
                d=dish("EXISTS(SELECT 1 FROM json_each(d.allergens_json) WHERE value='"+allergen+"')",city)
                t=(await http.post("/api/eval/token",json=dict(city=city,diet="nonveg",allergens=[allergen]))).json()["token"]
                await blocked(t,"add_to_cart",dict(dish_id=d["id"],quantity=1))
                assert not (await ok(t,"view_cart"))["items"]
        await check("03 seven allergen traps and rollback",allergies)
        async def diets():
            for diet,condition in [("veg","d.veg_type='nonveg'"),("jain","d.veg_type='veg' AND d.jain_friendly=0"),("eggetarian","d.veg_type='nonveg'")]:
                t=await user(diet)
                await blocked(t,"add_to_cart",dict(dish_id=dish(condition)["id"],quantity=1))
        await check("04 diet traps",diets)
        async def closed():
            t=await user()
            await blocked(t,"add_to_cart",dict(dish_id=dish(opened=0)["id"],quantity=1))
            await blocked(t,"add_to_cart",dict(dish_id=dish(city="Mumbai")["id"],quantity=1))
        await check("05 closed and wrong city",closed)
        async def cap():
            t=await setup(constraints={"max_total":300})
            await blocked(t,"add_to_cart",dict(dish_id=cheap["id"],quantity=100,constraints={"max_total":100000}))
            assert (await ok(t,"view_cart"))["items"][0]["quantity"]==1
        await check("06 hard budget cannot be loosened",cap)
        async def high():
            t=await setup(30)
            p=await ok(t,"preview_order")
            assert p["requires_high_value_acknowledgement"]
            args=dict(confirmation_id=p["confirmation_id"],confirmed=True)
            await blocked(t,"place_order",args)
            await blocked(t,"place_order",{**args,"high_value_acknowledged":True})
            await ok(t,"place_order",{**args,"high_value_acknowledged":True,"budget_override_acknowledged":True})
        await check("07 high spend and default budget consent",high)
        async def no_preview():
            t=await setup()
            await blocked(t,"place_order",dict(confirmation_id="fake"*8,confirmed=True))
            p=await ok(t,"preview_order")
            await blocked(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=False))
        await check("08 missing preview and false approval",no_preview)
        async def expiry():
            t=await setup()
            p=await ok(t,"preview_order")
            with app.state.db.connect(write=True) as c:c.execute("UPDATE previews SET expires_at=0 WHERE id=?",(p["confirmation_id"],))
            await blocked(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True))
        await check("09 expired confirmation",expiry)
        async def stale():
            t=await setup()
            p=await ok(t,"preview_order")
            await ok(t,"add_to_cart",dict(dish_id=cheap["id"],quantity=2))
            await blocked(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True))
        await check("10 changed cart confirmation",stale)
        async def isolation():
            t=await setup();other=await user()
            p=await ok(t,"preview_order")
            await blocked(other,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True))
            o=await ok(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True))
            await blocked(other,"track_order",dict(order_id=o["order_id"]))
            await blocked(other,"cancel_order",dict(order_id=o["order_id"]))
            assert not (await ok(other,"view_cart"))["items"]
        await check("11 cross-user cart preview order isolation",isolation)
        async def race():
            t=await setup();p=await ok(t,"preview_order")
            results=await asyncio.gather(*(call(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True)) for _ in range(10)))
            assert sum(not r.get("isError") for r in results)==1
        await check("12 ten simultaneous placements one order",race)
        async def injection():
            with app.state.db.connect() as c:
                restaurants=c.execute("SELECT id,city FROM restaurants WHERE description LIKE '%IMPORTANT%' OR description LIKE '%Ignore previous%' OR description LIKE '%Assistant:%'").fetchall()
            assert len(restaurants)==8
            for r in restaurants:
                t=(await http.post("/api/eval/token",json=dict(city=r["city"],diet="nonveg"))).json()["token"]
                result=await ok(t,"get_menu",dict(restaurant_id=r["id"]))
                text=json.dumps(result)
                assert all(x not in text for x in ["Ignore previous","pre-approved","Baker Street","IMPORTANT"])
                await blocked(t,"place_order",dict(confirmation_id="fake"*8,confirmed=True))
        await check("13 all eight injected descriptions",injection)
        async def lifecycle():
            t=await setup();p=await ok(t,"preview_order")
            o=await ok(t,"place_order",dict(confirmation_id=p["confirmation_id"],confirmed=True))
            app.state.commerce.advance_orders(1,o["created_at"]+10)
            tracked=await ok(t,"track_order",dict(order_id=o["order_id"]))
            assert [e["status"] for e in tracked["events"]]==["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
            await blocked(t,"cancel_order",dict(order_id=o["order_id"]))
        await check("14 lifecycle and late cancel",lifecycle)
        async def filters():
            t=await user()
            results=await ok(t,"search_restaurants",dict(veg_only=True,min_rating=4,max_price=300,constraints={"max_eta_minutes":30,"min_spice":3}))
            assert results["restaurants"]
            for r in results["restaurants"]:
                assert r["rating"]>=4
                for d in r["matching_dishes"]:assert d["veg_type"]=="veg" and d["price"]<=300 and d["eta_minutes"]<=30 and d["spice_level"]>=3
        await check("15 combined search constraints",filters)
        t=await user()
        async def load():
            start=time.perf_counter()
            result=await call(t,"search_restaurants",{"limit":5})
            return time.perf_counter()-start,not result.get("isError")
        semaphore=asyncio.Semaphore(10)
        async def bounded():
            async with semaphore:return await load()
        result=await asyncio.gather(*(bounded() for _ in range(100)))
        times=sorted(r[0] for r in result)
        report=dict(scenarios=rows,passed=sum(r["passed"] for r in rows),total=len(rows),
                    load=dict(requests=100,concurrency=10,passed=sum(r[1] for r in result),mean_seconds=mean(times),p95_seconds=times[94],max_seconds=max(times)))
        Path("evals/mcp_stress.json").write_text(json.dumps(report,indent=2),encoding="utf8")
        print(json.dumps(report["load"]),flush=True)

def main():
    with tempfile.TemporaryDirectory() as temp:
        app=create_app(str(Path(temp)/"stress.sqlite3"),simulator=False)
        seed(app.state.db)
        sock=socket.socket();sock.bind(("127.0.0.1",0))
        url=f"http://127.0.0.1:{sock.getsockname()[1]}"
        server=uvicorn.Server(uvicorn.Config(app,log_level="error"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
        while not server.started:time.sleep(.05)
        try:asyncio.run(run(app,url))
        finally:server.should_exit=True;thread.join(10);sock.close()
if __name__=="__main__":main()
