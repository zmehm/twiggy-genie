"""One targeted demo checkout above 500 rupees without a saved spending limit."""
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

import httpx


def main():
    base = sys.argv[1].rstrip('/')
    with httpx.Client(base_url=base, timeout=90) as client:
        issued = client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg'}).raise_for_status().json()
        client.headers['Authorization'] = 'Bearer '+issued['token']
        assert client.get('/api/profile').raise_for_status().json()['budget'] is None
        assert client.get('/api/payments/config').raise_for_status().json() == {'mode':'test','real_money':False}

        def tool(name,args=None,blocked=False):
            for attempt in range(3):
                response = client.post('/mcp',headers={'Accept':'application/json, text/event-stream'},json={
                    'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args or {}}
                })
                if response.status_code in (502,503,504) and name in {'search_restaurants','get_menu','view_cart','track_order'} and attempt<2:
                    time.sleep(attempt+1)
                    continue
                break
            result = response.raise_for_status().json()['result']
            assert bool(result.get('isError')) == blocked, name
            return result.get('structuredContent')

        restaurants = tool('search_restaurants',{'query':'masala dosa'})['restaurants']
        dish = next(d for r in restaurants for d in r['matching_dishes'] if 250 < d['price'] < 1000)
        cart = tool('add_to_cart',{'dish_id':dish['id'],'quantity':2})
        assert cart['total'] > 500 and cart['constraints']['max_total'] is None
        preview = tool('preview_order')
        assert not preview['requires_budget_override'] and not preview['requires_high_value_acknowledgement']
        approval = {'confirmation_id':preview['confirmation_id'],'confirmed':True}
        tool('place_order',approval,blocked=True)
        payment = client.post('/api/payments',json=approval).raise_for_status().json()
        assert payment['amount'] == cart['total']
        paid = client.post(urlsplit(payment['payment_url']).path,json={'simulate':True}).raise_for_status().json()
        order = tool('track_order',{'order_id':paid['order_id']})
        assert order['cart']['total'] == cart['total']
        assert sum(i['quantity'] for i in order['cart']['items']) == 2
        assert not tool('view_cart')['items']
    report = dict(base_url=base,passed=True,saved_budget=None,quantity=2,total_inr=cart['total'],
                  budget_override_required=False,demo_payment_amount_inr=payment['amount'],
                  order_status=order['status'],real_money=False,sample_intents_rerun=0)
    path=Path(__file__).resolve().parents[1]/'evals/public_optional_spending.json'
    path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
