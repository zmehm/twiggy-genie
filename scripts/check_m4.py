"""Targeted live Genie turns; no sample-intent rerun or order placement."""
import json
from pathlib import Path
import httpx

base='https://twiggy-genie-6nco.onrender.com'
report={'base_url':base,'sample_intents_rerun':0,'turns':[]}
with httpx.Client(base_url=base,timeout=360) as c:
    token=c.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg'}).raise_for_status().json()['token']
    c.headers['Authorization']='Bearer '+token
    for message in ['Make it two','Order one Paneer Butter Masala from Tadka Cafe 73','Make it two','Swap the paneer for something less spicy']:
        print('Testing:',message,flush=True)
        r=c.post('/api/chat',json={'message':message}).raise_for_status()
        events=[json.loads(line) for line in r.text.splitlines() if line]
        cart=c.get('/api/cart').raise_for_status().json()
        row={'message':message,'events':events,'cart':cart}
        if any(e.get('preview') for e in events):
            row['preview']=c.post('/api/orders/preview').raise_for_status().json()
            row['preview'].get('cart',{}).pop('address',None)
        # Profile address is not needed in a published test trace.
        cart.pop('address',None)
        report['turns'].append(row)
        Path('evals/public_m4_bengaluru.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        print(json.dumps({'text':''.join(e.get('text','') for e in events),'tools':[e['calling'] for e in events if 'calling' in e],'preview':any(e.get('preview') for e in events),'errors':[e['error'] for e in events if 'error' in e],'quantities':[i['quantity'] for i in cart['items']]},ensure_ascii=True),flush=True)
