import json

import pytest

from twiggy import agent


@pytest.mark.parametrize("diet,unsafe", [
    ("veg", "Would you like non‑vegetarian chicken biryani?"),
    ("veg", "Try an egg biryani instead."),
    ("jain", "Can we relax your Jain diet?"),
    ("eggetarian", "How about fish biryani?"),
])
def test_unsafe_fragmented_reply_never_emitted(client, monkeypatch, diet, unsafe):
    async def fake(*args):
        yield "SAY "
        for char in unsafe:
            yield char
    monkeypatch.setattr(agent, "generate", fake)
    token = client.post('/api/eval/token', json={'diet':diet,'city':'Bengaluru'}).json()['token']
    response = client.post('/api/chat', headers={'Authorization':'Bearer '+token}, json={'message':'recommend something'})
    events = [json.loads(line) for line in response.text.splitlines()]
    text = ''.join(event.get('text','') for event in events)
    assert 'saved' in text and 'Bengaluru' in text
    assert not agent.dietary_reply_conflict(text, diet)
    assert not any('error' in event for event in events)


def test_bare_biryani_explains_actual_city_absence(client, headers, monkeypatch):
    calls = []
    async def fake(*args):
        calls.append(1)
        assert len(calls) == 1
        yield json.dumps({'tool':'search_restaurants','args':{'query':'biryani'}})
    monkeypatch.setattr(agent, 'generate', fake)
    response = client.post('/api/chat', headers=headers, json={'message':'biryani'})
    text = ''.join(json.loads(line).get('text','') for line in response.text.splitlines())
    assert 'Bengaluru catalogue' in text and 'no biryani listings' in text
    assert 'vegetarian dish in Bengaluru?' in text
    assert not agent.dietary_reply_conflict(text, 'veg')
    assert not client.get('/api/cart', headers=headers).json()['items']


def test_filters_do_not_become_false_city_absence(client, headers, monkeypatch):
    async def fake(*args):
        yield json.dumps({'tool':'search_restaurants','args':{'query':'dosa','max_price':1}})
    monkeypatch.setattr(agent, 'generate', fake)
    response = client.post('/api/chat', headers=headers, json={'message':'dosa'})
    text = ''.join(json.loads(line).get('text','') for line in response.text.splitlines())
    assert 'Listings exist in Bengaluru' in text
    assert 'search filters' in text


def test_bare_food_guard_does_not_capture_negative_or_edit():
    from twiggy.matching import requested_dish
    names = ['Paneer Biryani', 'Chicken Biryani']
    assert requested_dish('biryani', names, []) == 'biryani'
    assert requested_dish('paneer biryani please', names, []) == 'paneer biryani'
    assert requested_dish('no biryani', names, []) is None
    assert requested_dish('make biryani less spicy', names, []) is None
