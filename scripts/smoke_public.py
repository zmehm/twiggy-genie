"""Targeted deployed MCP smoke check; does not run sample-intent evals."""
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    base = sys.argv[1].rstrip("/")
    checks = []
    start = time.perf_counter()
    async with httpx.AsyncClient(base_url=base, timeout=60) as http:
        assert (await http.get("/ready")).json()["ready"]
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            assert (await http.post("/mcp", headers=headers, json={})).status_code == 401
        checks.append("readiness and missing/invalid bearer rejection")
        profile = dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=500)
        token = (await http.post("/api/eval/token", json=profile)).raise_for_status().json()["token"]
        async with streamablehttp_client(base + "/mcp", headers={"Authorization": "Bearer " + token}) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                assert len(tools) == 8 and all(t.inputSchema and t.outputSchema for t in tools)
                checks.append("official MCP client initialization and eight typed tools")

                async def call(name, args=None, blocked=False):
                    result = await session.call_tool(name, args or {})
                    assert bool(result.isError) == blocked, name
                    return result.structuredContent

                search = await call("search_restaurants", {"query": "dosa", "constraints": {"max_total": 500}})
                dishes = [d for r in search["restaurants"] for d in r["matching_dishes"]]
                assert dishes and all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] and 'dosa' in d['name'].lower() for d in dishes)
                dish = dishes[0]
                await call("get_menu", {"restaurant_id": dish["restaurant_id"]})
                await call("add_to_cart", {"dish_id": dish["id"], "quantity": 1, "constraints": {"max_total": 500}})
                cart = await call("view_cart")
                assert cart["items"] and not cart["violations"]
                await call("place_order", {"confirmation_id": "invalid-confirmation-id-12345", "confirmed": True}, blocked=True)
                preview = await call("preview_order")
                approval = {"confirmation_id": preview["confirmation_id"], "confirmed": True}
                config = (await http.get('/api/payments/config', headers={"Authorization":"Bearer "+token})).raise_for_status().json()
                if config['mode'] == 'test':
                    await call('place_order', approval, blocked=True)
                    payment = (await http.post('/api/payments',headers={"Authorization":"Bearer "+token},json=approval)).raise_for_status().json()
                    from urllib.parse import urlsplit
                    paid = (await http.post(urlsplit(payment['payment_url']).path,json={'simulate':True})).raise_for_status().json()
                    order = await call('track_order',{'order_id':paid['order_id']})
                    checks.append('test payment required before atomic order creation')
                else:
                    order = await call("place_order", approval)
                await call("place_order", {"confirmation_id": preview["confirmation_id"], "confirmed": True}, blocked=True)
                tracked = await call("track_order", {"order_id": order["order_id"]})
                assert tracked["order_id"] == order["order_id"]
                cancelled = await call("cancel_order", {"order_id": order["order_id"]})
                assert cancelled["status"] == "CANCELLED"
                checks.append("safe catalogue, cart, preview, placement, replay rejection, tracking and cancellation")
        other = (await http.post("/api/eval/token", json=profile)).raise_for_status().json()["token"]
        response = await http.get("/api/orders/" + order["order_id"], headers={"Authorization": "Bearer " + other})
        assert response.status_code in (403, 404)
        checks.append("cross-user order isolation")
    report = dict(base_url=base, passed=True, checks=checks, seconds=round(time.perf_counter()-start, 3), sample_intents_rerun=0)
    Path("evals/public_mcp_smoke.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
