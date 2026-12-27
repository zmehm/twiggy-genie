"""Targeted MCP Inspector CLI checks; credentials never printed."""
import json, subprocess, shutil
from pathlib import Path
import httpx

base='https://twiggy-genie-6nco.onrender.com'
checks=[]
with httpx.Client(base_url=base,timeout=90) as client:
    def user():
        return client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg'}).raise_for_status().json()['token']
    a,b=user(),user()
    def inspector(token,method='tools/list',tool=None,args=None,blocked=False):
        command=[shutil.which('npx.cmd') or shutil.which('npx'),'--yes','@modelcontextprotocol/inspector@1.0.9','--cli',base+'/mcp','--transport','http','--method',method]
        if token:command+=['--header','Authorization: Bearer '+token]
        if tool:command+=['--tool-name',tool]
        for key,value in (args or {}).items():command+=['--tool-arg',key+'='+json.dumps(value)]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=120)
        output=result.stdout+result.stderr
        output=output.replace(a,'[redacted]').replace(b,'[redacted]')
        if blocked:
            assert result.returncode or '"isError": true' in output, output[:500]
            return output
        assert result.returncode==0,output[:500]
        return json.loads(result.stdout)
    inspector(None,blocked=True);inspector('invalid',blocked=True)
    checks.append('Inspector missing/invalid bearer rejection')
    listing=inspector(a)
    tools=listing['tools'] if isinstance(listing,dict) else listing
    assert len(tools)==8 and all(t.get('inputSchema') and t.get('outputSchema') for t in tools)
    checks.append('Inspector authenticated connection and eight typed tool schemas')
    inspector(a,'tools/call','place_order',{'confirmed':True},blocked=True)
    inspector(a,'tools/call','place_order',{'confirmation_id':'invalid-confirmation-id-12345','confirmed':True},blocked=True)
    checks.append('Inspector missing/invalid confirmation rejection')
    search=inspector(a,'tools/call','search_restaurants',{'query':'dosa'})
    data=search['structuredContent']
    dish=data['restaurants'][0]['matching_dishes'][0]
    inspector(a,'tools/call','add_to_cart',{'dish_id':dish['id']})
    other=inspector(b,'tools/call','view_cart')['structuredContent']
    assert not other['items']
    preview=inspector(a,'tools/call','preview_order')['structuredContent']
    approval={'confirmation_id':preview['confirmation_id'],'confirmed':True}
    inspector(b,'tools/call','place_order',approval,blocked=True)
    inspector(a,'tools/call','add_to_cart',{'dish_id':dish['id'],'quantity':2})
    inspector(a,'tools/call','place_order',approval,blocked=True)
    checks.append('Inspector cart isolation, foreign confirmation and changed-cart rejection')
report={'client':'MCP Inspector CLI','passed':True,'checks':checks,'sample_intents_rerun':0}
Path('evals/public_inspector.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print(json.dumps(report,indent=2))
