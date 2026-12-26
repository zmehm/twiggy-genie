"""A real HTTP listener and the official MCP client exercise transport + auth + tools."""
import asyncio
import socket
import threading
import time

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def test_official_mcp_client(app):
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="error",lifespan="on"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.05)
    assert server.started

    async def run():
        url=f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(base_url=url,trust_env=False) as http:
            assert (await http.post("/mcp",json={})).status_code==401
            token=(await http.post("/api/eval/token",json={"diet":"veg","city":"Bengaluru","allergens":["peanut"]})).json()["token"]
        async with httpx.AsyncClient(headers={"Authorization":f"Bearer {token}"},trust_env=False) as http:
            async with streamable_http_client(url+"/mcp",http_client=http) as (read,write,_):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    tools=(await session.list_tools()).tools
                    assert {t.name for t in tools}=={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}
                    assert all(t.inputSchema and t.outputSchema for t in tools)
                    result=await session.call_tool("search_restaurants",{"constraints":{"max_total":300}})
                    assert not result.isError,str(result)
                    assert result.structuredContent["restaurants"]
                    restaurant=result.structuredContent["restaurants"][0]
                    menu=await session.call_tool("get_menu",{"restaurant_id":restaurant["id"]})
                    assert not menu.isError
                    dish=restaurant["matching_dishes"][0]
                    cart=await session.call_tool("add_to_cart",{"dish_id":dish["id"],"constraints":{"max_total":300}})
                    assert not cart.isError,str(cart)
                    assert (await session.call_tool("view_cart",{})).structuredContent["items"]
                    bad=await session.call_tool("place_order",{"confirmation_id":"x"*32,"confirmed":True})
                    assert bad.isError
                    preview=await session.call_tool("preview_order",{})
                    assert not preview.isError,str(preview)
                    order=await session.call_tool("place_order",{"confirmation_id":preview.structuredContent["confirmation_id"],"confirmed":True})
                    assert not order.isError,str(order)
                    order_id=order.structuredContent["order_id"]
                    assert (await session.call_tool("track_order",{"order_id":order_id})).structuredContent["status"]=="PLACED"
                    assert (await session.call_tool("cancel_order",{"order_id":order_id})).structuredContent["status"]=="CANCELLED"
                    replay=await session.call_tool("place_order",{"confirmation_id":preview.structuredContent["confirmation_id"],"confirmed":True})
                    assert replay.isError
    try:
        asyncio.run(run())
    finally:
        server.should_exit=True
        thread.join(timeout=10)
        sock.close()
