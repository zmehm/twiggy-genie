"""Explicit test payments. No UPI URI, bank details or real-money gateway calls."""
import html
import os
import secrets
import time

import segno
from fastapi import Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .errors import CommerceError
from .models import Place


def payment_mode():
    mode = os.getenv("TWIGGY_PAYMENT_MODE", "demo")
    if mode not in ("demo", "test"):
        raise CommerceError("PAYMENT_CONFIGURATION", "Unsupported payment mode", 503)
    return mode


class TestApproval(BaseModel):
    simulate: bool


def install(app, commerce, user):
    db = commerce.db

    def test_only():
        if payment_mode() != "test":
            raise CommerceError("TEST_PAYMENT_DISABLED", "Test checkout is disabled", 404)

    def get_payment(conn, payment_id, user_id):
        row = conn.execute("SELECT * FROM payments WHERE id=? AND user_id=?", (payment_id,user_id)).fetchone()
        if not row:
            raise CommerceError("PAYMENT_NOT_FOUND", "No such payment for this account", 404)
        return row

    def view(row, base):
        base = os.getenv("TWIGGY_PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or base
        url = base.rstrip("/") + "/pay/test/" + row["public_token"]
        return dict(id=row["id"], mode="test", status=row["status"], amount=row["amount_paise"]/100,
                    currency="INR", expires_at=row["expires_at"], payment_url=url,
                    qr_image=segno.make_qr(url).svg_data_uri(scale=6,light="white"),
                    order_id=row["order_id"], expired=row["expires_at"]<=time.time())

    @app.get("/api/payments/config")
    def config(user_id=user):
        return {"mode":payment_mode(), "real_money":False}

    @app.post("/api/payments")
    def create(request: Request, approval: Place, user_id=user):
        test_only()
        with db.connect(write=True) as conn:
            existing = conn.execute("SELECT * FROM payments WHERE preview_id=? AND user_id=?", (approval.confirmation_id,user_id)).fetchone()
            if existing:
                return view(existing,str(request.base_url))
            cart = commerce._checkout_quote(conn,user_id,approval)
            preview = conn.execute("SELECT expires_at FROM previews WHERE id=?", (approval.confirmation_id,)).fetchone()
            payment_id = secrets.token_urlsafe(24)
            conn.execute("INSERT INTO payments(id,user_id,preview_id,amount_paise,status,public_token,approval_json,expires_at,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (payment_id,user_id,approval.confirmation_id,round(cart.total*100),"PENDING",secrets.token_urlsafe(32),approval.model_dump_json(),preview["expires_at"],time.time()))
            return view(get_payment(conn,payment_id,user_id),str(request.base_url))

    @app.get("/api/payments/{payment_id}")
    def status(payment_id: str, request: Request, user_id=user):
        test_only()
        with db.connect() as conn:
            return view(get_payment(conn,payment_id,user_id),str(request.base_url))

    def by_token(conn, token):
        row = conn.execute("SELECT * FROM payments WHERE public_token=?", (token,)).fetchone()
        if not row:
            raise CommerceError("PAYMENT_NOT_FOUND", "Test payment link not found", 404)
        return row

    @app.get("/pay/test/{token}", response_class=HTMLResponse)
    def test_page(token: str):
        test_only()
        with db.connect() as conn:
            row = by_token(conn,token)
        amount = f"{row['amount_paise']/100:.2f}"
        disabled = "disabled" if row["status"]=="PAID" or row["expires_at"]<=time.time() else ""
        # No buyer PII, bearer token, real payment URI or third-party assets on this page.
        return HTMLResponse("""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Twiggy test payment</title><style>body{font:18px system-ui;background:#faf7f2;padding:24px;max-width:480px;margin:50px auto}button{background:#db5125;color:white;padding:16px;border:0;border-radius:12px;font:inherit}strong{color:#a43b14}</style>
<h1>Test payment</h1><strong>No money will be charged.</strong>
<p>This is a Twiggy simulation, not PhonePe, UPI or a bank payment page.</p>
<h2>INR """+html.escape(amount)+"""</h2><p id="paymentState">Payment status: """+html.escape(row["status"])+"""</p>
<button id="pay" """+disabled+""">Simulate successful payment</button><p id="status" role="status"></p>
<script>document.getElementById('pay').onclick=async()=>{
 const b=document.getElementById('pay'),s=document.getElementById('status');b.disabled=true;
 try{const r=await fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({simulate:true})});
 const d=await r.json();if(!r.ok)throw Error(d.error?.message||'Test payment failed');
 document.getElementById('paymentState').textContent='Payment status: PAID';
 s.textContent='Test payment successful. Order placed. Return to Genie to track it.';
 }catch(e){s.textContent=e.message;b.disabled=false}
}</script>""",headers={"Cache-Control":"no-store","Referrer-Policy":"no-referrer",
                        "X-Frame-Options":"DENY"})

    @app.post("/pay/test/{token}")
    def simulate(token: str, body: TestApproval):
        test_only()
        if not body.simulate:
            raise CommerceError("TEST_APPROVAL_REQUIRED", "Approve the simulated payment explicitly")
        with db.connect(write=True) as conn:
            row = by_token(conn,token)
            if row["status"] == "PAID":
                return {"status":"PAID", "order_id":row["order_id"]}
            if row["expires_at"] <= time.time():
                raise CommerceError("PAYMENT_EXPIRED", "Test payment expired; review the cart again", 409)
            approval = Place.model_validate_json(row["approval_json"])
            cart = commerce._checkout_quote(conn,row["user_id"],approval)
            if round(cart.total*100) != row["amount_paise"]:
                raise CommerceError("PAYMENT_AMOUNT_CHANGED", "Review the cart again", 409)
            conn.execute("UPDATE payments SET status='PAID' WHERE id=?", (row["id"],))
            order = commerce._place_order(conn,row["user_id"],approval)
            conn.execute("UPDATE payments SET order_id=? WHERE id=?", (order.order_id,row["id"]))
            return {"status":"PAID", "order_id":order.order_id}
