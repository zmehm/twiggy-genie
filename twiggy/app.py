import asyncio
from contextlib import asynccontextmanager, suppress
import os
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request, Depends, Path
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from .auth import Auth
from .commerce import Commerce
from .config import CITIES
from .db import Database
from .errors import CommerceError
from .mcp_server import create_mcp
from .models import (Profile, Signup, Login, Address, Search, MenuRequest, CartChange, Place,
                     SearchResult, MenuResult, CartView, PreviewView, OrderView)


class BoundaryMiddleware:
    """Pure ASGI middleware preserves MCP streaming/cancellation and rejects unauthenticated requests."""
    def __init__(self, app, auth):
        self.app, self.auth = app, auth
        self.attempts = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope,receive,send)
        path, method = scope["path"], scope["method"]
        headers = dict(scope["headers"])
        if method == "OPTIONS":
            return await self.app(scope,receive,send)
        if path in ("/api/auth/signup", "/api/auth/login", "/api/eval/token"):
            key = (scope.get("client") or ("unknown",))[0]
            now = time.monotonic()
            attempts = self.attempts[key]
            while attempts and attempts[0] < now-60:
                attempts.popleft()
            if len(attempts) >= 60:
                return await JSONResponse({"error":{"code":"RATE_LIMITED","message":"Try again in a minute"}},status_code=429)(scope,receive,send)
            attempts.append(now)
            # Bound memory for hosts receiving requests from many source IPs.
            if len(self.attempts)>10000:
                self.attempts.clear()
        protected = path == "/mcp" or path.startswith("/mcp/") or (path.startswith("/api/") and path not in ("/api/auth/signup","/api/auth/login","/api/eval/token"))
        if protected:
            header = headers.get(b"authorization", b"").decode("latin-1")
            scheme, _, token = header.partition(" ")
            try:
                if scheme.lower() != "bearer" or not token:
                    raise CommerceError("UNAUTHORIZED", "Bearer token required", 401)
                scope["twiggy_user_id"] = await run_in_threadpool(self.auth.resolve,token)
                scope["twiggy_token"] = token
            except CommerceError as error:
                return await JSONResponse({"error":{"code":error.code,"message":error.message}},status_code=401,headers={"WWW-Authenticate":"Bearer"})(scope,receive,send)
        return await self.app(scope,receive,send)


def create_app(db_path: str | None = None, simulator: bool = True) -> FastAPI:
    db = Database(db_path)
    auth, commerce = Auth(db), Commerce(db)
    from urllib.parse import urlsplit
    external = os.getenv("TWIGGY_PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL", "")
    public_host = urlsplit(external).hostname if external else None
    hosts = [h.strip() for h in os.getenv("TWIGGY_ALLOWED_HOSTS","localhost,127.0.0.1,testserver").split(",") if h.strip()]
    origins = [o.strip() for o in os.getenv("TWIGGY_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if public_host:
        hosts.append(public_host)
        origins.append(external.rstrip("/"))
    mcp = create_mcp(commerce,hosts,origins)
    mcp_app = mcp.streamable_http_app()

    async def simulate():
        interval = float(os.getenv("TWIGGY_SIMULATOR_INTERVAL_SECONDS", "15"))
        if interval<=0:
            raise ValueError("Simulator interval must be positive")
        while True:
            await run_in_threadpool(commerce.advance_orders,interval)
            await asyncio.sleep(min(interval,1))

    @asynccontextmanager
    async def lifespan(app):
        async with mcp.session_manager.run():
            task = asyncio.create_task(simulate()) if simulator else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(title="Twiggy Commerce",version="0.1.0",lifespan=lifespan)
    app.state.db,app.state.auth,app.state.commerce = db,auth,commerce
    app.add_middleware(BoundaryMiddleware,auth=auth)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=["GET","POST","PUT","DELETE","OPTIONS"],
                       allow_headers=["Authorization","Content-Type","Mcp-Session-Id","MCP-Protocol-Version"],expose_headers=["Mcp-Session-Id"])

    @app.exception_handler(CommerceError)
    async def commerce_error(request, error):
        return JSONResponse({"error":{"code":error.code,"message":error.message}},status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        # Do not echo password or token inputs in validation errors.
        return JSONResponse({"error":{"code":"INVALID_INPUT","message":"Request validation failed",
                            "fields":[{"location":list(e["loc"]),"message":e["msg"]} for e in error.errors()]}},status_code=422)

    def user(request: Request):
        return request.scope["twiggy_user_id"]

    @app.get("/health")
    def health():
        with db.connect() as conn:
            counts = {table:conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("restaurants","dishes")}
        return {"status":"ok","catalogue":counts}

    @app.get("/ready")
    def ready():
        from .llm import settings
        config = settings()
        with db.connect() as conn:
            seeded = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 3000
        available = seeded and bool(config["key"])
        return JSONResponse({"ready":available,"catalogue_seeded":seeded,
                             "model_configured":bool(config["key"])},status_code=200 if available else 503)

    @app.post("/api/eval/token")
    def eval_token(profile: Profile):
        if os.getenv("TWIGGY_EVAL_ENABLED","true").lower() != "true":
            raise CommerceError("NOT_FOUND","Evaluation token issuance is disabled",404)
        if profile.address is None:
            lat,lng = CITIES[profile.city]
            profile = profile.model_copy(update={"address":Address(label=f"Demo city-centre address, {profile.city}",lat=lat,lng=lng,is_demo=True)})
        return auth.create(profile)

    @app.post("/api/auth/signup",status_code=201)
    def signup(body: Signup):
        return auth.create(body.profile,body.email,body.password)

    @app.post("/api/auth/login")
    def login(body: Login):
        return auth.login(body.email,body.password)

    @app.post("/api/auth/logout")
    def logout(request: Request):
        auth.logout(request.scope["twiggy_token"])
        return {"ok":True}

    @app.get("/api/profile",response_model=Profile)
    def profile(user_id=Depends(user)):
        return auth.profile(user_id)

    @app.put("/api/profile",response_model=Profile)
    def update_profile(body: Profile,user_id=Depends(user)):
        return auth.update_profile(user_id,body)

    @app.post("/api/restaurants/search",response_model=SearchResult)
    def search(body: Search,user_id=Depends(user)):
        return commerce.search_restaurants(user_id,body)

    @app.get("/api/restaurants/{restaurant_id}/menu",response_model=MenuResult)
    def menu(restaurant_id: str = Path(pattern=r"^R\d{3}$"),user_id=Depends(user)):
        return commerce.get_menu(user_id,MenuRequest(restaurant_id=restaurant_id))

    @app.get("/api/cart",response_model=CartView)
    def cart(user_id=Depends(user)):
        return commerce.view_cart(user_id)

    @app.post("/api/cart/items",response_model=CartView)
    def cart_change(body: CartChange,user_id=Depends(user)):
        return commerce.add_to_cart(user_id,body)

    @app.post("/api/orders/preview",response_model=PreviewView)
    def preview(user_id=Depends(user)):
        return commerce.preview_order(user_id)

    @app.post("/api/orders",response_model=OrderView,status_code=201)
    def place(body: Place,user_id=Depends(user)):
        return commerce.place_order(user_id,body)

    @app.get("/api/orders/{order_id}/events")
    async def order_events(request: Request, order_id: str, user_id=Depends(user)):
        from fastapi.responses import StreamingResponse
        await run_in_threadpool(commerce.track_order, user_id, order_id)

        async def updates():
            sent = 0
            while not await request.is_disconnected():
                try:
                    await run_in_threadpool(auth.resolve, request.scope["twiggy_token"])
                except CommerceError:
                    return
                current = await run_in_threadpool(commerce.track_order, user_id, order_id)
                for event in current.events[sent:]:
                    yield "data: " + event.model_dump_json() + "\n\n"
                    sent += 1
                if current.status in ("DELIVERED", "CANCELLED"):
                    return
                await asyncio.sleep(1)

        return StreamingResponse(updates(), media_type="text/event-stream",
                                 headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

    @app.get("/api/orders/{order_id}",response_model=OrderView)
    def track(order_id: str,user_id=Depends(user)):
        return commerce.track_order(user_id,order_id)

    @app.post("/api/orders/{order_id}/cancel",response_model=OrderView)
    def cancel(order_id: str,user_id=Depends(user)):
        return commerce.cancel_order(user_id,order_id)

    @app.get("/login", include_in_schema=False)
    @app.get("/signup", include_in_schema=False)
    @app.get("/", include_in_schema=False)
    def genie():
        from pathlib import Path
        from fastapi.responses import FileResponse
        return FileResponse(Path(__file__).with_name("genie.html"))

    @app.get("/food-photos.json", include_in_schema=False)
    def food_photos():
        from pathlib import Path
        from fastapi.responses import FileResponse
        return FileResponse(Path(__file__).with_name("food_photos.json"), media_type="application/json")

    @app.get("/food-photos", include_in_schema=False)
    def food_photo_credits():
        from pathlib import Path
        from fastapi.responses import FileResponse
        return FileResponse(Path(__file__).with_name("food_photos.html"))

    import pathlib
    from fastapi.staticfiles import StaticFiles
    app.mount("/assets", StaticFiles(directory=pathlib.Path(__file__).with_name("static")), name="assets")

    # FastAPI routes take precedence; the SDK's own /mcp remains exactly /mcp.
    from .agent import install
    install(app)
    from .payments import install as install_payments
    install_payments(app, commerce, Depends(user))
    app.mount("/",mcp_app)
    return app
