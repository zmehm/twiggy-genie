"""Browser regression check with a synthetic chat response and no model usage."""
import asyncio
import json
import runpy
import sys
from pathlib import Path

from playwright.async_api import Browser, Response, async_playwright

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
sys.argv=["eval_genie.py","capture-test","http://127.0.0.1:8021/"]
evaluator=runpy.run_path(str(root/"scripts/eval_genie.py"),run_name="capture_check")
original_new_page=Browser.new_page
original_text=Response.text

async def no_response_body(self):
    raise RuntimeError("Network.getResponseBody deliberately unavailable")

async def new_page(self,*args,**kwargs):
    page=await original_new_page(self,*args,**kwargs)
    events=[{"usage":{"inputTokens":10,"outputTokens":5,"totalTokens":15}},
            {"text":"What cuisine would you like?"}]
    await page.route("**/api/chat",lambda route:route.fulfill(
        status=200,content_type="application/x-ndjson",
        body="".join(json.dumps(e)+chr(10) for e in events)))
    return page

async def main():
    Browser.new_page=new_page
    Response.text=no_response_body
    try:
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(channel="msedge",headless=True)
            case=next(c for c in evaluator["cases"] if c["id"]==4)
            result=await evaluator["evaluate"](browser,case)
            assert result["success"],result
            assert result["usage"][0]["totalTokens"]==15
            assert result["reply"]=="What cuisine would you like?"
            await browser.close()
            print("PASS: Edge captured chat events and usage without Response.text or Network.getResponseBody.")
    finally:
        Browser.new_page=original_new_page
        Response.text=original_text

asyncio.run(main())
