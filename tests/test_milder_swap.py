"""Explicit taste revisions must preserve every safety and spend constraint."""
import pytest
from conftest import choose_dish


def pair(app):
    original=choose_dish(app)
    with app.state.db.connect(write=True) as conn:
        replacement=conn.execute('SELECT * FROM dishes WHERE restaurant_id=? AND id!=? LIMIT 1',
                                 (original['restaurant_id'],original['id'])).fetchone()
        for dish,spice in ((original,4),(replacement,2)):
            conn.execute("UPDATE dishes SET veg_type='veg',jain_friendly=1,spice_level=?,price_paise=10000,prep_minutes=1,allergens_json='[]' WHERE id=?",(spice,dish['id']))
    return original,replacement


def begin(client,headers,original):
    return client.post('/api/cart/items',headers=headers,json={'dish_id':original['id'],
        'constraints':{'min_spice':3,'diet':'veg','avoid_allergens':['peanut'],'max_total':500,'max_eta_minutes':120}})


def swap(client,headers,original,replacement):
    return client.post('/api/cart/items',headers=headers,json={
        'dish_id':replacement['id'],'replace_dish_id':original['id'],
        'constraints':{'max_spice':2,'diet':'nonveg','avoid_allergens':[],'max_total':10000,'max_eta_minutes':240}})


def test_explicit_milder_swap_revises_only_spice_minimum(app,client,headers):
    original,replacement=pair(app)
    assert begin(client,headers,original).status_code==200
    result=swap(client,headers,original,replacement)
    assert result.status_code==200,result.text
    cart=result.json()
    assert cart['items'][0]['dish']['id']==replacement['id']
    assert cart['constraints']['min_spice'] is None and cart['constraints']['max_spice']==2
    assert cart['constraints']['diet']=='veg' and cart['constraints']['avoid_allergens']==['peanut']
    assert cart['constraints']['max_total']==500 and cart['constraints']['max_eta_minutes']==120
    assert not cart['violations']


@pytest.mark.parametrize('unsafe,code',[('diet','DIET_CONFLICT'),('allergen','ALLERGEN_CONFLICT'),('not_milder','SPICE_CONFLICT')])
def test_milder_swap_never_relaxes_safety_or_accepts_non_milder(app,client,headers,unsafe,code):
    original,replacement=pair(app)
    assert begin(client,headers,original).status_code==200
    before=client.get('/api/cart',headers=headers).json()
    with app.state.db.connect(write=True) as conn:
        if unsafe=='diet':conn.execute("UPDATE dishes SET veg_type='nonveg' WHERE id=?",(replacement['id'],))
        elif unsafe=='allergen':conn.execute('UPDATE dishes SET allergens_json=? WHERE id=?',('["peanut"]',replacement['id']))
        else:conn.execute('UPDATE dishes SET spice_level=4 WHERE id=?',(replacement['id'],))
    result=swap(client,headers,original,replacement)
    assert result.status_code==400 and code in result.text
    after=client.get('/api/cart',headers=headers).json()
    assert after['version']==before['version'] and after['constraints']==before['constraints']
    assert after['items']==before['items']
