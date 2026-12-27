import json
from conftest import choose_dish


def test_edit_then_model_prose_still_requests_preview(client,headers,app,monkeypatch):
    from twiggy import agent
    dish=choose_dish(app)
    calls=[]
    async def fake(*args):
        calls.append(1)
        if len(calls)==1:
            yield json.dumps({'tool':'add_to_cart','args':{'dish_id':dish['id'],'quantity':2}})
        else:
            yield 'SAY Your cart is updated.'
    monkeypatch.setattr(agent,'generate',fake)
    result=client.post('/api/chat',headers=headers,json={'message':'Add two meals'})
    events=[json.loads(line) for line in result.text.splitlines()]
    assert events[-1]=={'preview':True}
    assert client.get('/api/cart',headers=headers).json()['items'][0]['quantity']==2
    with app.state.db.connect() as conn:
        assert conn.execute('SELECT count(*) FROM orders').fetchone()[0]==0
