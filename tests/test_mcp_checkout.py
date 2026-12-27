"""The public eight-tool contract stays usable alongside Genie test payments."""
import pytest
from urllib.parse import urlsplit

from conftest import choose_dish


def call(client, headers, name, args=None):
    return client.post('/mcp',headers={**headers,'Accept':'application/json, text/event-stream'},json={
        'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args or {}}}).json()['result']


def prepare(client, headers, app, monkeypatch, quantity=1):
    monkeypatch.setenv('TWIGGY_PAYMENT_MODE','test')
    dish=choose_dish(app)
    result=call(client,headers,'add_to_cart',{'dish_id':dish['id'],'quantity':quantity})
    assert not result.get('isError')
    preview=call(client,headers,'preview_order')['structuredContent']
    return dish,preview,{'confirmation_id':preview['confirmation_id'],'confirmed':True}


def test_eight_mcp_tools_complete_demo_checkout_without_payment_handoff(client,headers,app,monkeypatch):
    _,_,approval=prepare(client,headers,app,monkeypatch)
    assert client.post('/api/orders',headers=headers,json=approval).json()['error']['code']=='PAYMENT_REQUIRED'
    order=call(client,headers,'place_order',approval)
    assert not order.get('isError') and order['structuredContent']['status']=='PLACED'
    assert not call(client,headers,'view_cart')['structuredContent']['items']
    assert 'CONFIRMATION_USED' in str(call(client,headers,'place_order',approval))
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]==1
        assert conn.execute('SELECT COUNT(*) FROM payments').fetchone()[0]==0


@pytest.mark.parametrize('change,code',[
    ('invalid','INVALID_CONFIRMATION'),('expired','CONFIRMATION_EXPIRED'),
    ('foreign','INVALID_CONFIRMATION'),('changed','CART_CHANGED'),('unconfirmed','validation error'),
])
def test_direct_mcp_checkout_retains_confirmation_guards(client,headers,app,monkeypatch,change,code):
    dish,_,approval=prepare(client,headers,app,monkeypatch)
    actor=headers
    if change=='invalid':approval['confirmation_id']='invalid-confirmation-12345'
    elif change=='expired':
        with app.state.db.connect(write=True) as conn:
            conn.execute('UPDATE previews SET expires_at=0')
    elif change=='foreign':
        token=client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg'}).json()['token']
        actor={'Authorization':'Bearer '+token}
    elif change=='changed':call(client,headers,'add_to_cart',{'dish_id':dish['id'],'quantity':2})
    else:approval['confirmed']=False
    result=call(client,actor,'place_order',approval)
    assert result.get('isError') and code.casefold() in str(result).casefold()
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]==0


def test_direct_mcp_checkout_retains_high_value_and_preference_consent(client,headers,app,monkeypatch):
    dish=choose_dish(app)
    quantity=int(2000/(dish['price_paise']/100))+1
    _,preview,approval=prepare(client,headers,app,monkeypatch,quantity)
    assert preview['requires_high_value_acknowledgement'] and preview['requires_budget_override']
    assert 'HIGH_VALUE_CONFIRMATION_REQUIRED' in str(call(client,headers,'place_order',approval))
    approval['high_value_acknowledged']=True
    assert 'BUDGET_CONFIRMATION_REQUIRED' in str(call(client,headers,'place_order',approval))
    approval['budget_override_acknowledged']=True
    assert not call(client,headers,'place_order',approval).get('isError')


def test_pending_upi_cannot_duplicate_order_placed_through_mcp(client,headers,app,monkeypatch):
    _,_,approval=prepare(client,headers,app,monkeypatch)
    payment=client.post('/api/payments',headers=headers,json=approval).json()
    order=call(client,headers,'place_order',approval)
    assert not order.get('isError')
    response=client.post(urlsplit(payment['payment_url']).path,json={'simulate':True})
    assert response.status_code==409 and 'CONFIRMATION_USED' in response.text
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]==1
        assert conn.execute('SELECT status FROM payments').fetchone()[0]=='PENDING'
