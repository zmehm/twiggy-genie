from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import pytest

from conftest import choose_dish


def checkout(client, headers, app, monkeypatch):
    monkeypatch.setenv('TWIGGY_PAYMENT_MODE','test')
    dish = choose_dish(app)
    client.post('/api/cart/items',headers=headers,json={'dish_id':dish['id'],'quantity':1}).raise_for_status()
    preview = client.post('/api/orders/preview',headers=headers).json()
    approval = {'confirmation_id':preview['confirmation_id'],'confirmed':True}
    payment = client.post('/api/payments',headers=headers,json=approval).raise_for_status().json()
    return dish, approval, payment, urlsplit(payment['payment_url']).path


def test_test_payment_gates_rest_mcp_and_atomically_places_once(client,headers,app,monkeypatch):
    _,approval,payment,path = checkout(client,headers,app,monkeypatch)
    assert payment['mode']=='test' and payment['status']=='PENDING' and not payment['order_id']
    assert payment['qr_image'].startswith('data:image/svg+xml')
    assert client.post('/api/orders',headers=headers,json=approval).json()['error']['code']=='PAYMENT_REQUIRED'
    result=client.post('/mcp',headers={**headers,'Accept':'application/json, text/event-stream'},json={
        'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'place_order','arguments':approval}}).json()['result']
    assert result['isError'] and 'PAYMENT_REQUIRED' in str(result)
    assert client.get('/api/cart',headers=headers).json()['items']
    page=client.get(path)
    assert 'No money will be charged' in page.text and 'PhonePe' in page.text and 'Google Pay' in page.text
    assert 'QR code for this Twiggy demo checkout' in page.text and 'Simulate payment' in page.text
    assert '__AMOUNT__' not in page.text and '__QR__' not in page.text
    assert client.post(path,json={'simulate':False}).status_code==400
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:client.post(path,json={'simulate':True}),range(2)))
    assert all(r.status_code==200 for r in responses)
    assert len({r.json()['order_id'] for r in responses})==1
    assert not client.get('/api/cart',headers=headers).json()['items']
    status=client.get('/api/payments/'+payment['id'],headers=headers).json()
    assert status['status']=='PAID' and status['order_id']==responses[0].json()['order_id']
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT count(*) FROM orders').fetchone()[0]==1


@pytest.mark.parametrize('change',['cart','expired','profile'])
def test_changed_or_expired_payment_creates_no_order(client,headers,app,monkeypatch,change):
    dish,_,payment,path=checkout(client,headers,app,monkeypatch)
    if change=='cart':
        client.post('/api/cart/items',headers=headers,json={'dish_id':dish['id'],'quantity':2})
    elif change=='profile':
        profile=client.get('/api/profile',headers=headers).json()
        profile['budget']=600
        client.put('/api/profile',headers=headers,json=profile)
    else:
        with app.state.db.connect(write=True) as conn:
            conn.execute('UPDATE payments SET expires_at=0 WHERE id=?',(payment['id'],))
    assert client.post(path,json={'simulate':True}).status_code==409
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT count(*) FROM orders').fetchone()[0]==0
        assert conn.execute('SELECT status FROM payments').fetchone()[0]=='PENDING'


def test_payment_isolation_and_mode_gate(client,headers,app,monkeypatch):
    _,approval,payment,path=checkout(client,headers,app,monkeypatch)
    other=client.post('/api/eval/token',json={'city':'Bengaluru'}).json()['token']
    assert client.get('/api/payments/'+payment['id'],headers={'Authorization':'Bearer '+other}).status_code==404
    assert client.post('/api/payments',headers={'Authorization':'Bearer '+other},json=approval).status_code==404
    assert client.get('/api/payments/'+payment['id']).status_code==401
    assert client.post('/pay/test/not-a-valid-token',json={'simulate':True}).status_code==404
    monkeypatch.setenv('TWIGGY_PAYMENT_MODE','demo')
    assert client.get(path).status_code==404
    assert client.post(path,json={'simulate':True}).status_code==404
