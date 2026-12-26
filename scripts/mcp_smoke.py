"""Read-only SDK smoke check: python scripts/mcp_smoke.py --token TOKEN."""
import argparse
import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run(url, token):
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"},trust_env=False) as http:
        async with streamable_http_client(url,http_client=http) as (read,write,_):
            async with ClientSession(read,write) as session:
                await session.initialize()
                tools=await session.list_tools()
                print("Tools:", ", ".join(t.name for t in tools.tools))
                result=await session.call_tool("search_restaurants",{"limit":2})
                if result.isError:
                    raise RuntimeError(result.content)
                print(json.dumps(result.structuredContent,indent=2,ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8000/mcp")
    parser.add_argument("--token",required=True)
    args=parser.parse_args()
    asyncio.run(run(args.url,args.token))
