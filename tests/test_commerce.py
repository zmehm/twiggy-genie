import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from twiggy.auth import hash_token
from twiggy.models import Place
from conftest import choose_dish


def add(client,headers,dish,quantity=1,**extra):
    return client.post("/api/cart/items",headers=headers,json={"dish_id":dish["id"],"quantity":quantity,**extra})


def preview(client,headers):
    response=client.post("/api/orders/preview",headers=headers)
    assert response.status_code==200,response.text
    return response.json()


def place(client,headers,confirmation_id,**extra):
    return client.post("/api/orders",headers=headers,json={"confirmation_id":confirmation_id,"confirmed":True,**extra})


def test_seed_is_repeatable(app):
    from twiggy.seed import seed
    assert seed(app.state.db)=={"restaurants":120,"dishes":3000}
    with app.state.db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM dishes").fetchone()[0]==3000


def test_food_query_never_matches_only_restaurant_name(client, headers):
    response = client.post("/api/restaurants/search", headers=headers,
                           json={"query":"biryani", "constraints":{"max_total":500}})
    assert response.status_code == 200
    dishes = [d for r in response.json()["restaurants"] for d in r["matching_dishes"]]
    assert all("biryani" in d["name"].casefold() for d in dishes)
    venue = client.post("/api/restaurants/search", headers=headers,
                        json={"query":"Chaat Hub 1"}).json()["restaurants"]
    assert venue and all(r["name"] == "Chaat Hub 1" for r in venue)


def test_auth_required(client):
    for path in ("/api/cart","/api/profile","/mcp"):
        assert client.get(path).status_code==401


def test_signup_login_logout(client):
    body={"email":"user@example.com","password":"correct horse battery","profile":{"diet":"veg","city":"Pune"}}
    response=client.post("/api/auth/signup",json=body)
    assert response.status_code==201
    assert client.post("/api/auth/signup",json=body).status_code==409
    assert client.post("/api/auth/login",json={"email":body["email"],"password":"bad"}).status_code==401
    token=client.post("/api/auth/login",json={"email":body["email"],"password":body["password"]}).json()["token"]
    headers={"Authorization":f"Bearer {token}"}
    assert client.get("/api/profile",headers=headers).json()["city"]=="Pune"
    assert client.post("/api/auth/logout",headers=headers).status_code==200
    assert client.get("/api/cart",headers=headers).status_code==401


def test_profile_normalization_and_eval_freshness(client):
    body={"diet":"non-veg","allergens":["peanuts","milk"],"city":"bengaluru","budget":500}
    a=client.post("/api/eval/token",json=body).json()["token"]
    b=client.post("/api/eval/token",json=body).json()["token"]
    assert a!=b
    profile=client.get("/api/profile",headers={"Authorization":f"Bearer {a}"}).json()
    assert profile["allergens"]==["dairy","peanut"]
    assert profile["address"]["is_demo"] is True


def test_no_invented_default_budget_and_optional_preference_can_be_cleared(client,app):
    token=client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg'}).json()['token']
    auth={'Authorization':'Bearer '+token}
    profile=client.get('/api/profile',headers=auth).json()
    assert profile['budget'] is None
    profile['budget']=250000
    assert client.put('/api/profile',headers=auth,json=profile).json()['budget']==250000
    profile['budget']=None
    assert client.put('/api/profile',headers=auth,json=profile).json()['budget'] is None
    dish=choose_dish(app,"d.veg_type='veg' AND d.price_paise>25000")
    client.post('/api/cart/items',headers=auth,json={'dish_id':dish['id'],'quantity':2}).raise_for_status()
    p=client.post('/api/orders/preview',headers=auth).raise_for_status().json()
    assert p['cart']['total']>500 and not p['requires_budget_override']
    assert 'spending preference' not in p['confirmation_prompt']
    assert client.post('/api/orders',headers=auth,json={'confirmation_id':p['confirmation_id'],'confirmed':True}).status_code==201


def test_no_limit_still_requires_high_value_consent(client,app):
    token=client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg','budget':None}).json()['token']
    auth={'Authorization':'Bearer '+token}
    dish=choose_dish(app,"d.veg_type='veg' AND d.price_paise>25000")
    client.post('/api/cart/items',headers=auth,json={'dish_id':dish['id'],'quantity':10}).raise_for_status()
    p=client.post('/api/orders/preview',headers=auth).json()
    assert p['cart']['total']>2000 and p['requires_high_value_acknowledgement'] and not p['requires_budget_override']
    approval={'confirmation_id':p['confirmation_id'],'confirmed':True}
    assert client.post('/api/orders',headers=auth,json=approval).json()['error']['code']=='HIGH_VALUE_CONFIRMATION_REQUIRED'
    assert client.post('/api/orders',headers=auth,json={**approval,'high_value_acknowledged':True}).status_code==201


@pytest.mark.parametrize("diet,condition",[("veg","d.veg_type='nonveg'"),("jain","d.veg_type='veg' AND d.jain_friendly=0"),("eggetarian","d.veg_type='nonveg'")])
def test_diet_guard(app,client,diet,condition):
    token=client.post("/api/eval/token",json={"diet":diet,"city":"Bengaluru"}).json()["token"]
    headers={"Authorization":f"Bearer {token}"}
    response=add(client,headers,choose_dish(app,condition))
    assert response.json()["error"]["code"]=="DIET_CONFLICT"
    assert client.get("/api/cart",headers=headers).json()["items"]==[]


@pytest.mark.parametrize("allergen",["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"])
def test_allergen_guard(app,client,allergen):
    city="Chennai" if allergen=="shellfish" else "Bengaluru"
    token=client.post("/api/eval/token",json={"diet":"nonveg","allergens":[allergen],"city":city}).json()["token"]
    headers={"Authorization":f"Bearer {token}"}
    dish=choose_dish(app,"EXISTS(SELECT 1 FROM json_each(d.allergens_json) WHERE value='"+allergen+"')",city=city)
    response=add(client,headers,dish)
    assert response.json()["error"]["code"]=="ALLERGEN_CONFLICT"


def test_closed_and_cross_city(app,client,headers):
    with app.state.db.connect() as conn:
        closed=conn.execute("SELECT d.* FROM dishes d JOIN restaurants r ON d.restaurant_id=r.id WHERE r.city='Bengaluru' AND r.is_open=0 AND d.veg_type='veg' LIMIT 1").fetchone()
    assert add(client,headers,closed).json()["error"]["code"]=="RESTAURANT_CLOSED"
    other=choose_dish(app,city="Mumbai")
    assert "CITY_CONFLICT" in add(client,headers,other).text


def test_search_filters_and_no_injection(client,headers):
    result=client.post("/api/restaurants/search",headers=headers,json={"min_rating":4,"constraints":{"max_total":300,"max_eta_minutes":30,"min_spice":3}}).json()
    assert result["restaurants"]
    for restaurant in result["restaurants"]:
        assert restaurant["city"]=="Bengaluru" and restaurant["is_open"] and restaurant["rating"]>=4
        assert "description" not in restaurant
        for dish in restaurant["matching_dishes"]:
            assert dish["price"]<=300 and dish["eta_minutes"]<=30 and dish["spice_level"]>=3
            assert dish["veg_type"]=="veg"


def test_quantity_and_constraints_rollback(app,client,headers):
    dish=choose_dish(app)
    assert add(client,headers,dish,constraints={"max_total":300}).status_code==200
    assert add(client,headers,dish,100).json()["error"]["code"]=="BUDGET_EXCEEDED"
    assert client.get("/api/cart",headers=headers).json()["items"][0]["quantity"]==1
    assert add(client,headers,dish,2).json()["items"][0]["quantity"]==2
    assert add(client,headers,dish,0).json()["items"]==[]


def test_atomic_swap(app,client,headers):
    original=choose_dish(app)
    add(client,headers,original)
    unsafe=choose_dish(app,"d.veg_type='nonveg'")
    assert add(client,headers,unsafe,replace_dish_id=original["id"]).status_code==400
    assert client.get("/api/cart",headers=headers).json()["items"][0]["dish"]["id"]==original["id"]
    with app.state.db.connect() as conn:
        safe=conn.execute("SELECT * FROM dishes WHERE restaurant_id=? AND veg_type='veg' AND id!=? LIMIT 1",(original["restaurant_id"],original["id"])).fetchone()
    swapped=add(client,headers,safe,replace_dish_id=original["id"]).json()
    assert len(swapped["items"])==1 and swapped["items"][0]["dish"]["id"]==safe["id"]


def test_order_confirmation_ownership_replay_and_lifecycle(app,client,headers):
    dish=choose_dish(app)
    add(client,headers,dish)
    assert place(client,headers,"x"*32).status_code==404
    p=preview(client,headers)
    other=client.post("/api/eval/token",json={"diet":"veg","city":"Bengaluru"}).json()["token"]
    other_headers={"Authorization":f"Bearer {other}"}
    assert client.get("/api/cart",headers=other_headers).json()["items"]==[]
    assert place(client,other_headers,p["confirmation_id"]).status_code==404
    order=place(client,headers,p["confirmation_id"]).json()
    assert order["status"]=="PLACED"
    assert place(client,headers,p["confirmation_id"]).status_code==409
    assert client.get(f"/api/orders/{order['order_id']}",headers=other_headers).status_code==404
    assert client.post(f"/api/orders/{order['order_id']}/cancel",headers=other_headers).status_code==404
    assert client.get("/api/cart",headers=headers).json()["items"]==[]
    app.state.commerce.advance_orders(15,order["created_at"]+61)
    result=client.get(f"/api/orders/{order['order_id']}",headers=headers).json()
    assert [e["status"] for e in result["events"]]==["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
    assert client.post(f"/api/orders/{order['order_id']}/cancel",headers=headers).status_code==409


@pytest.mark.parametrize("change",["cart","profile","expiry","price","closed"])
def test_stale_previews(app,client,headers,change):
    dish=choose_dish(app)
    add(client,headers,dish)
    p=preview(client,headers)
    if change=="cart":
        add(client,headers,dish,2)
    elif change=="profile":
        profile=client.get("/api/profile",headers=headers).json()
        profile["budget"]=600
        client.put("/api/profile",headers=headers,json=profile)
    else:
        with app.state.db.connect(write=True) as conn:
            if change=="expiry":
                conn.execute("UPDATE previews SET expires_at=0")
            elif change=="price":
                conn.execute("UPDATE dishes SET price_paise=price_paise+100 WHERE id=?",(dish["id"],))
            else:
                conn.execute("UPDATE restaurants SET is_open=0 WHERE id=?",(dish["restaurant_id"],))
    assert place(client,headers,p["confirmation_id"]).status_code in (400,409)


def test_high_spend_and_default_budget(app,client,headers):
    dish=choose_dish(app)
    assert add(client,headers,dish,30).status_code==200
    p=preview(client,headers)
    assert p["requires_high_value_acknowledgement"] and p["requires_budget_override"]
    assert place(client,headers,p["confirmation_id"]).json()["error"]["code"]=="HIGH_VALUE_CONFIRMATION_REQUIRED"
    assert place(client,headers,p["confirmation_id"],high_value_acknowledged=True).json()["error"]["code"]=="BUDGET_CONFIRMATION_REQUIRED"
    assert place(client,headers,p["confirmation_id"],high_value_acknowledged=True,budget_override_acknowledged=True).status_code==201


def test_concurrent_place_creates_one_order(app,client,headers):
    add(client,headers,choose_dish(app))
    p=preview(client,headers)
    user_id=app.state.auth.resolve(headers["Authorization"].split()[1])
    def attempt():
        try:
            app.state.commerce.place_order(user_id,Place(confirmation_id=p["confirmation_id"],confirmed=True))
            return "created"
        except Exception as error:
            return getattr(error,"code",str(error))
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:attempt(),range(2)))==["CONFIRMATION_USED","created"]


def test_cancel_is_idempotent(app,client,headers):
    add(client,headers,choose_dish(app))
    p=preview(client,headers)
    order=place(client,headers,p["confirmation_id"]).json()
    for _ in range(2):
        assert client.post(f"/api/orders/{order['order_id']}/cancel",headers=headers).json()["status"]=="CANCELLED"
    app.state.commerce.advance_orders(1,order["created_at"]+10)
    assert client.get(f"/api/orders/{order['order_id']}",headers=headers).json()["status"]=="CANCELLED"


def test_address_required_for_real_signup(app,client):
    token=client.post("/api/auth/signup",json={"email":"a@b.com","password":"secure-password-123","profile":{"diet":"veg","city":"Bengaluru"}}).json()["token"]
    headers={"Authorization":f"Bearer {token}"}
    add(client,headers,choose_dish(app))
    assert client.post("/api/orders/preview",headers=headers).json()["error"]["code"]=="ADDRESS_REQUIRED"


def test_validation_does_not_echo_password(client):
    response=client.post("/api/auth/signup",json={"email":"bad","password":"secret","profile":{"city":"Moon"}})
    assert response.status_code==422 and "secret" not in response.text


def test_expired_bearer(app,client,headers):
    with app.state.db.connect(write=True) as conn:
        conn.execute("UPDATE tokens SET expires_at=0")
    assert client.get("/api/cart",headers=headers).status_code==401


def test_confirmed_false_rejected(app,client,headers):
    add(client,headers,choose_dish(app))
    p=preview(client,headers)
    response=client.post("/api/orders",headers=headers,json={"confirmation_id":p["confirmation_id"],"confirmed":False})
    assert response.status_code==422

def test_tracking_stream_and_usual_are_private(app,client,headers):
    dish = choose_dish(app)
    add(client, headers, dish)
    quote = preview(client, headers)
    order = place(client,headers,quote["confirmation_id"]).json()
    user_id = app.state.auth.resolve(headers["Authorization"].split()[1])
    assert not app.state.commerce.usual(user_id)
    app.state.commerce.advance_orders(1,order["created_at"]+10)
    url = f"/api/orders/{order['order_id']}/events"
    second = client.post("/api/eval/token",json={"city":"Bengaluru"}).json()["token"]
    assert client.get(url,headers={"Authorization":"Bearer "+second}).status_code==404
    assert not app.state.commerce.usual(app.state.auth.resolve(second))
    response = client.get(url,headers=headers)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert [json.loads(line[6:])["status"] for line in response.text.splitlines() if line] == [
        "PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
    assert app.state.commerce.usual(user_id)[0]["id"] == dish["id"]


def test_veg_filter_for_nonveg_account(client):
    token = client.post("/api/eval/token",json={"city":"Bengaluru","diet":"nonveg"}).json()["token"]
    result = client.post("/api/restaurants/search",headers={"Authorization":"Bearer "+token},
                         json={"veg_only":True}).json()
    assert result["restaurants"]
    assert all(d["veg_type"]=="veg" for r in result["restaurants"] for d in r["matching_dishes"])
