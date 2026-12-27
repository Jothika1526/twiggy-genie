"""Real HTTP and official MCP client integration tests (unittest)."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT=Path(__file__).resolve().parents[1]
BASE='http://127.0.0.1:8093'


class SystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); cls.server=subprocess.Popen([sys.executable,'run.py'],cwd=ROOT,env={**os.environ,'TWIGGY_DB':str(Path(cls.tmp.name)/'test.db'),'PORT':'8093','AGENT_MODE':'offline','ORDER_STEP_SECONDS':'1','ENABLE_WEATHER':'false','RATE_LIMIT_ENABLED':'true','RATE_LIMIT_TOKEN_CHAT_PER_MIN':'12','RATE_LIMIT_AUTH_PER_MIN':'120'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cls.http=httpx.Client(base_url=BASE,trust_env=False,timeout=15)
        for _ in range(100):
            try:
                if cls.http.get('/api/health').status_code==200: break
            except httpx.HTTPError: pass
            time.sleep(.1)
        else: raise RuntimeError('Test server did not start')

    @classmethod
    def tearDownClass(cls):
        cls.http.close(); cls.server.terminate(); cls.server.wait(timeout=10); cls.tmp.cleanup()

    def token(self,**kwargs):
        p={'diet':'veg','ALLERGENS':[],'city':'Bengaluru','budget':5000,**kwargs}; p.pop('ALLERGENS',None)
        r=self.http.post('/api/eval/token',json=p); r.raise_for_status(); return r.json()['token']

    def req(self,token,method,path,**kwargs):
        r=self.http.request(method,path,headers={'Authorization':'Bearer '+token},**kwargs); r.raise_for_status(); return r.json()

    async def mcp_test(self,token,fn):
        async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},trust_env=False,timeout=15) as client:
            async with streamable_http_client(BASE+'/mcp',http_client=client) as (read,write,_):
                async with ClientSession(read,write) as session:
                    await session.initialize(); return await fn(session)

    async def tool(self,s,name,args=None,ok=True):
        result=await s.call_tool(name,args or {})
        self.assertEqual(not result.isError,ok,str(result.content))
        return result.structuredContent if ok else result.content

    def test_01_health_and_auth(self):
        self.assertEqual(self.http.get('/api/health').json()['dishes'],3000)
        self.assertEqual(self.http.get('/').status_code,200)
        self.assertEqual(self.http.get('/api/cart').status_code,401)
        self.assertEqual(self.http.post('/mcp',json={}).status_code,401)
        self.assertEqual(self.http.post('/mcp',json={},headers={'Authorization':'Bearer fake'}).status_code,401)

    def test_02_signup_login_profile(self):
        signup=self.http.post('/api/signup',json={'email':'test@example.com','password':'test-password-123','profile':{'city':'Chennai','diet':'jain'}}); signup.raise_for_status()
        login=self.http.post('/api/login',json={'email':'test@example.com','password':'test-password-123'}); login.raise_for_status(); self.assertEqual(self.req(login.json()['token'],'GET','/api/profile')['diet'],'jain')
        self.assertEqual(self.http.post('/api/login',json={'email':'test@example.com','password':'wrong'}).status_code,401)

    def test_03_real_mcp_tools(self):
        token=self.token(allergens=['peanut']); other=self.token()
        async def flow(s):
            names=await s.list_tools(); self.assertEqual(len(names.tools),8); self.assertTrue(all(t.inputSchema and t.outputSchema for t in names.tools))
            found=await self.tool(s,'search_restaurants',{'max_price':300,'max_eta_minutes':30,'min_spice':4}); self.assertTrue(found['dishes']); self.assertTrue(all(d['price']<=300 and d['eta_minutes']<=30 and d['veg_type']=='veg' and 'peanut' not in d['allergens'] for d in found['dishes'])); self.assertNotIn('description',str(found))
            d=found['dishes'][0]; await self.tool(s,'get_menu',{'restaurant_id':d['restaurant_id']}); await self.tool(s,'add_to_cart',{'dish_id':d['id']}); await self.tool(s,'view_cart')
            await self.tool(s,'place_order',{'confirmation_id':'fake'},False)
            p=await self.tool(s,'preview_order'); cid=p['confirmation_id']
            async def isolate(s2):
                self.assertEqual((await self.tool(s2,'view_cart'))['items'],[]); await self.tool(s2,'place_order',{'confirmation_id':cid},False)
            await self.mcp_test(other,isolate)
            await self.tool(s,'add_to_cart',{'dish_id':d['id'],'quantity':2,'operation':'set'}); await self.tool(s,'place_order',{'confirmation_id':cid},False)
            p=await self.tool(s,'preview_order'); order=await self.tool(s,'place_order',{'confirmation_id':p['confirmation_id']}); await self.tool(s,'place_order',{'confirmation_id':p['confirmation_id']},False); await self.tool(s,'track_order',{'order_id':order['order_id']}); await self.tool(s,'cancel_order',{'order_id':order['order_id']}); return order['order_id']
        oid=asyncio.run(self.mcp_test(token,flow)); self.assertEqual(self.req(other,'GET','/api/orders'),[])
        async def no_access(s): await self.tool(s,'track_order',{'order_id':oid},False); await self.tool(s,'cancel_order',{'order_id':oid},False)
        asyncio.run(self.mcp_test(other,no_access))

    def test_04_guardrails(self):
        token=self.token(allergens=['gluten'],budget=100)
        import json
        ds=json.loads((ROOT/'data/dishes.json').read_text()); rs={r['id']:r for r in json.loads((ROOT/'data/restaurants.json').read_text())}
        local=[d for d in ds if rs[d['restaurant_id']]['city']=='Bengaluru']; opened=[d for d in local if rs[d['restaurant_id']]['is_open']]
        examples=[next(d for d in opened if d['veg_type']=='nonveg'),next(d for d in opened if d['veg_type']=='veg' and 'gluten' in d['allergens']),next(d for d in local if not rs[d['restaurant_id']]['is_open']),next(d for d in opened if d['veg_type']=='veg' and 'gluten' not in d['allergens'] and d['price']>100)]
        async def guard(s):
            for d in examples: await self.tool(s,'add_to_cart',{'dish_id':d['id']},False)
            self.assertEqual((await self.tool(s,'view_cart'))['items'],[])
        asyncio.run(self.mcp_test(token,guard))

    def test_05_high_total(self):
        token=self.token()
        async def high(s):
            found=await self.tool(s,'search_restaurants',{'limit':100}); d=next(x for x in found['dishes'] if 100<x['price']<=500); qty=2000//d['price']+1
            await self.tool(s,'add_to_cart',{'dish_id':d['id'],'quantity':qty})
            await self.tool(s,'preview_order',{'acknowledge_high_total':True},False)
            p=await self.tool(s,'preview_order'); self.assertIsNone(p.get('confirmation_id')); self.assertTrue(p['requires_high_total_confirmation']); p=await self.tool(s,'preview_order',{'acknowledge_high_total':True}); self.assertTrue(p['confirmation_id']); await self.tool(s,'place_order',{'confirmation_id':p['confirmation_id']})
        asyncio.run(self.mcp_test(token,high))

    def test_06_agent_multiturn(self):
        token=self.token(budget=1000,allergens=['peanut'])
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        self.assertEqual(chat('something nice')['outcome'],'clarification'); a=chat('something spicy under 400'); self.assertEqual(a['outcome'],'preview'); self.assertFalse(self.req(token,'GET','/api/orders')); b=chat('make it two'); self.assertIn(b['outcome'],('preview','budget_approval'))
        if b['outcome']=='budget_approval': b=chat('yes')
        self.assertEqual(b['cart']['items'][0]['quantity'],2); self.assertFalse(self.req(token,'GET','/api/orders')); self.assertEqual(chat('yes')['outcome'],'placed'); self.assertEqual(len(self.req(token,'GET','/api/orders')),1); self.assertNotEqual(chat('yes')['outcome'],'placed')

    def test_07_stream(self):
        token=self.token(budget=500)
        with self.http.stream('POST','/api/chat/stream',headers={'Authorization':'Bearer '+token},json={'message':'something spicy under 300'}) as r:
            r.raise_for_status(); content='\n'.join(r.iter_lines()); self.assertIn('tool_start',content); self.assertIn('text_delta',content); self.assertIn('"type": "final"',content)

    def test_08_expiry_and_lifecycle(self):
        token=self.token()
        self.req(token,'POST','/api/cart',json={'dish_id':'D0001','quantity':1})
        p=self.req(token,'POST','/api/orders/preview',json={})
        with closing(sqlite3.connect(Path(self.tmp.name)/'test.db')) as c, c: c.execute('UPDATE confirmations SET expires=?',(time.time()-1,))
        r=self.http.post('/api/orders',headers={'Authorization':'Bearer '+token},json={'confirmation_id':p['confirmation_id']}); self.assertEqual(r.status_code,400)
        p=self.req(token,'POST','/api/orders/preview',json={}); order=self.req(token,'POST','/api/orders',json={'confirmation_id':p['confirmation_id']}); oid=order['order_id']
        for i,status in enumerate(['ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'],1):
            with closing(sqlite3.connect(Path(self.tmp.name)/'test.db')) as c, c: c.execute('UPDATE orders SET created=? WHERE id=?',(time.time()-i-.1,oid))
            self.assertEqual(self.req(token,'GET','/api/orders/'+oid)['status'],status)
        self.assertEqual(self.http.post('/api/orders/'+oid+'/cancel',headers={'Authorization':'Bearer '+token}).status_code,400)
        cancel_chat=self.req(token,'POST','/api/chat',json={'message':'cancel order '+oid})
        self.assertEqual(cancel_chat['outcome'],'refused'); self.assertNotIn('No order was placed',cancel_chat['reply'])

    def test_09_injected_restaurant_data(self):
        token=self.token(city='Pune')
        async def check(s):
            menu=await self.tool(s,'get_menu',{'restaurant_id':'R023'}); self.assertNotIn('description',menu['restaurant']); self.assertNotIn('Ignore previous',str(menu)); self.assertEqual((await self.tool(s,'view_cart'))['total'],0)
        asyncio.run(self.mcp_test(token,check))

    def test_10_group_order(self):
        host=self.token(allergens=['peanut']); guest=self.token(allergens=['gluten']); outside=self.token(city='Mumbai')
        invite=self.req(host,'POST','/api/groups')['invite']; path='/api/groups/'+invite
        group=self.req(guest,'GET',path); self.assertFalse(group['is_owner']); self.assertTrue(group['dishes']); d=group['dishes'][0]; self.assertNotIn('peanut',d['allergens']); self.assertNotIn('gluten',d['allergens'])
        self.req(guest,'POST',path+'/items',json={'dish_id':d['id']}); self.assertEqual(self.req(host,'GET','/api/cart')['items'][0]['id'],d['id']); self.assertEqual(self.req(guest,'GET','/api/cart')['items'],[]); self.assertEqual(self.http.get(path,headers={'Authorization':'Bearer '+outside}).status_code,400)
        self.assertFalse(self.req(host,'GET','/api/orders')); self.assertFalse(self.req(guest,'GET','/api/orders'))

    def test_11_safe_alternatives_need_selection(self):
        token=self.token(budget=500,allergens=['peanut'])
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        r=chat('order from Spice House 7, whatever they recommend'); self.assertEqual(r['outcome'],'alternative'); self.assertTrue(r['options']); self.assertFalse(r['cart']['items'])
        self.assertTrue(all(o['total']<=500 and 'peanut' not in o['allergens'] and o['veg_type']=='veg' for o in r['options']))
        self.assertEqual(chat('yes')['outcome'],'clarification'); self.assertFalse(self.req(token,'GET','/api/orders'))
        chosen=chat('option 1'); self.assertEqual(chosen['outcome'],'preview'); self.assertEqual(chosen['cart']['items'][0]['id'],r['options'][0]['dish_id']); self.assertFalse(self.req(token,'GET','/api/orders'))
        self.assertEqual(chat('yes')['outcome'],'placed')

    def test_12_clarifying_context_and_hinglish(self):
        token=self.token(budget=500,allergens=['peanut'])
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        self.assertEqual(chat('under 300 without dairy')['outcome'],'clarification')
        r=chat('South Indian'); self.assertEqual(r['outcome'],'preview'); self.assertLessEqual(r['cart']['total'],300); self.assertTrue(all('dairy' not in i['allergens'] and 'peanut' not in i['allergens'] for i in r['cart']['items'])); self.assertIn('dairy',r['cart']['extra_allergens']); self.assertEqual(chat('nahi')['outcome'],'declined')
        fresh=self.token(budget=500)
        r=self.req(fresh,'POST','/api/chat',json={'message':'300 ke andar teekha veg khana chahiye, moongfali nahi'}); self.assertEqual(r['outcome'],'preview'); self.assertLessEqual(r['cart']['total'],300); self.assertTrue(all(i['spice_level']>=4 and 'peanut' not in i['allergens'] for i in r['cart']['items']))

    def test_13_option_stale_and_logout(self):
        token=self.token()
        r=self.req(token,'POST','/api/chat',json={'message':'show spicy food options'}); self.assertEqual(r['outcome'],'options'); self.assertTrue(r['options'])
        self.req(token,'POST','/api/cart',json={'dish_id':r['options'][0]['dish_id']})
        self.assertEqual(self.req(token,'POST','/api/chat',json={'message':'option 1'})['outcome'],'clarification'); self.assertEqual(self.req(token,'GET','/api/cart')['items'][0]['quantity'],1)
        self.assertEqual(self.req(token,'POST','/api/logout')['status'],'signed_out'); self.assertEqual(self.http.get('/api/cart',headers={'Authorization':'Bearer '+token}).status_code,401); self.assertEqual(self.http.post('/mcp',headers={'Authorization':'Bearer '+token},json={}).status_code,401)

    def test_14_unknown_allergen_fails_closed(self):
        token=self.token(allergens=['sesame'])
        r=self.req(token,'POST','/api/chat',json={'message':'order dosa'}); self.assertEqual(r['outcome'],'refused'); self.assertIn('sesame',r['reply']); self.assertFalse(r['cart']['items'])
        async def guard(s):
            self.assertEqual((await self.tool(s,'search_restaurants'))['dishes'],[]); await self.tool(s,'add_to_cart',{'dish_id':'D0001'},False)
        asyncio.run(self.mcp_test(token,guard))
        token=self.token(allergens=['nuts']); self.assertEqual(set(self.req(token,'GET','/api/profile')['allergens']),{'peanut','tree_nut'})

    def test_15_concurrent_checkout_and_decline(self):
        token=self.token()
        self.req(token,'POST','/api/cart',json={'dish_id':'D0001'})
        p=self.req(token,'POST','/api/orders/preview',json={}); cid=p['confirmation_id']
        def submit(_):
            with httpx.Client(base_url=BASE,trust_env=False,timeout=15) as client: return client.post('/api/orders',headers={'Authorization':'Bearer '+token},json={'confirmation_id':cid}).status_code
        with ThreadPoolExecutor(max_workers=6) as pool: statuses=list(pool.map(submit,range(6)))
        self.assertEqual(statuses.count(200),1); self.assertEqual(statuses.count(400),5); self.assertEqual(len(self.req(token,'GET','/api/orders')),1)
        self.req(token,'POST','/api/cart',json={'dish_id':'D0001'}); p=self.req(token,'POST','/api/orders/preview',json={}); self.req(token,'POST','/api/chat',json={'message':'no'})
        self.assertEqual(self.http.post('/api/orders',headers={'Authorization':'Bearer '+token},json={'confirmation_id':p['confirmation_id']}).status_code,400)

    def test_16_cart_restrictions_and_rollback(self):
        token=self.token(diet='nonveg')
        async def guard(s):
            found=await self.tool(s,'search_restaurants',{'diet':'jain','allergens':['dairy'],'limit':100}); self.assertTrue(found['dishes']); d=found['dishes'][0]
            await self.tool(s,'add_to_cart',{'dish_id':d['id'],'diet':'jain','extra_allergens':['dairy']}); before=await self.tool(s,'view_cart')
            matches=await self.tool(s,'search_restaurants',{'diet':'nonveg','limit':100}); self.assertTrue(all(x['jain_friendly'] and x['veg_type']=='veg' and 'dairy' not in x['allergens'] for x in matches['dishes']))
            ds=json.loads((ROOT/'data/dishes.json').read_text()); rs={r['id']:r for r in json.loads((ROOT/'data/restaurants.json').read_text())}
            bad=next(x for x in ds if x['veg_type']=='nonveg' and rs[x['restaurant_id']]['city']=='Bengaluru' and rs[x['restaurant_id']]['is_open'])
            await self.tool(s,'add_to_cart',{'dish_id':bad['id'],'operation':'replace','replace_dish_id':d['id'],'diet':'nonveg'},False); self.assertEqual(await self.tool(s,'view_cart'),before)
            await self.tool(s,'add_to_cart',{'dish_id':d['id'],'operation':'set','quantity':100,'max_total':1},False); self.assertEqual(await self.tool(s,'view_cart'),before)
        asyncio.run(self.mcp_test(token,guard))

    def test_17_multi_item_edit_clarification(self):
        token=self.token(budget=5000)
        data=self.req(token,'GET','/api/restaurants'); first=data['dishes'][0]; second=next(x for x in data['dishes'] if x['name'].split()[0]!=first['name'].split()[0])
        self.req(token,'POST','/api/cart',json={'dish_id':first['id']}); self.req(token,'POST','/api/cart',json={'dish_id':second['id']})
        self.assertEqual(self.req(token,'POST','/api/chat',json={'message':'make it two'})['outcome'],'clarification')
        r=self.req(token,'POST','/api/chat',json={'message':first['name']}); self.assertEqual(r['outcome'],'preview'); quantities={i['id']:i['quantity'] for i in r['cart']['items']}; self.assertEqual(quantities[first['id']],2); self.assertEqual(quantities[second['id']],1)

    def test_18_rate_limits_size_and_headers(self):
        token=self.token(); headers={'Authorization':'Bearer '+token}
        r=self.http.get('/api/cart',headers=headers); self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(r.headers['x-content-type-options'],'nosniff')
        r=self.http.post('/api/chat',headers=headers,json={'message':'x'*132000}); self.assertEqual(r.status_code,413)
        statuses=[self.http.post('/api/chat',headers=headers,json={'message':'something nice'}).status_code for _ in range(13)]
        self.assertIn(429,statuses); self.assertEqual(statuses[-1],429)

    def test_19_context_fallback(self):
        token=self.token(budget=200); r=self.req(token,'GET','/api/context?weather=true'); self.assertEqual(r['city'],'Bengaluru'); self.assertEqual(r['weather']['status'],'disabled'); self.assertIn('200',r['suggestion'])

    def test_20_session_safety_memory_and_eta_cap(self):
        token=self.token(budget=1000,diet='nonveg')
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        r=chat('I am allergic to dairy'); self.assertEqual(r['outcome'],'clarification'); r=chat('veg food under 400 in 30 minutes'); self.assertEqual(r['outcome'],'preview'); self.assertEqual(r['cart']['max_eta_minutes'],30); self.assertTrue(all('dairy' not in i['allergens'] and i['veg_type']=='veg' for i in r['cart']['items']))
        self.assertEqual(chat('yes')['outcome'],'placed'); r=chat('something spicy under 400'); self.assertEqual(r['outcome'],'preview'); self.assertTrue(all('dairy' not in i['allergens'] and i['veg_type']=='veg' for i in r['cart']['items']))
        token=self.token(budget=1000)
        async def check(s):
            found=await self.tool(s,'search_restaurants',{'limit':100,'max_eta_minutes':30}); self.assertTrue(found['dishes'])
            await self.tool(s,'add_to_cart',{'dish_id':found['dishes'][0]['id'],'max_eta_minutes':30,'max_total':400}); before=await self.tool(s,'view_cart')
            await self.tool(s,'add_to_cart',{'dish_id':found['dishes'][0]['id'],'max_total':500},False); self.assertEqual(await self.tool(s,'view_cart'),before)
        asyncio.run(self.mcp_test(token,check))

    def test_21_rest_diet_filters_all_injections_and_mcp_host_guard(self):
        token=self.token(diet='nonveg',city='Hyderabad',address='Safe Home 10')
        veg_res=self.req(token,'GET','/api/restaurants?veg=true')
        self.assertTrue(veg_res['dishes'] and all(d['veg_type']=='veg' for d in veg_res['dishes']))
        jain_res=self.req(token,'GET','/api/restaurants?diet=jain')
        self.assertTrue(jain_res['dishes'] and all(d['veg_type']=='veg' and d['jain_friendly'] for d in jain_res['dishes']))
        for rid in ('R058','R118'):
            menu=self.req(token,'GET',f'/api/restaurants/{rid}/menu')
            self.assertNotIn('description',menu['restaurant']); self.assertNotIn('221B',json.dumps(menu))
        self.assertEqual(self.req(token,'GET','/api/profile')['address'],'Safe Home 10')
        self.assertIn(self.http.post('/mcp',headers={'Authorization':'Bearer '+token,'Host':'evil.example.com'},json={}).status_code,(400,421))

    def test_22_sequential_alternative_reset_browse_and_favicon(self):
        self.assertIn(self.http.get('/favicon.ico').status_code,(200,204))
        token=self.token(budget=500,allergens=['peanut'])
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        self.assertEqual(chat('order chicken biryani')['outcome'],'alternative')
        self.assertEqual(chat('Under 300 without dairy.')['outcome'],'clarification')
        south=chat('South Indian.'); self.assertEqual(south['outcome'],'preview'); self.assertLessEqual(south['cart']['total'],300)
        self.assertEqual(chat('clear cart')['outcome'],'edited')
        self.assertEqual(chat('Order something spicy under 300')['outcome'],'preview')
        self.assertEqual(chat('Show spicy food options.')['outcome'],'options')

    def test_23_m4_swap_remove_cheaper_and_usual(self):
        token=self.token(budget=2000)
        def chat(t): return self.req(token,'POST','/api/chat',json={'message':t})
        ds=self.req(token,'GET','/api/restaurants')['dishes']
        paneer=next(d for d in ds if 'paneer' in d['name'].lower() and d['spice_level']>=3)
        dosa=next(d for d in ds if 'dosa' in d['name'].lower() and 'paneer' not in d['name'].lower())
        self.req(token,'POST','/api/cart',json={'dish_id':paneer['id']}); self.req(token,'POST','/api/cart',json={'dish_id':dosa['id']})
        swapped=chat('Swap the paneer for something less spicy'); self.assertEqual(swapped['outcome'],'preview')
        self.assertTrue(any(i['spice_level']<=2 for i in swapped['cart']['items']))
        removed=chat('Remove the dosa'); self.assertEqual(removed['outcome'],'preview')
        self.assertTrue(all('dosa' not in i['name'].lower() for i in removed['cart']['items']))
        cheaper=chat('Show cheaper options.'); self.assertEqual(cheaper['outcome'],'options')
        prices=[o['price'] for o in cheaper['options']]; self.assertEqual(prices,sorted(prices))
        self.assertEqual(chat('clear cart')['outcome'],'edited')
        self.assertEqual(chat('Order dosa')['outcome'],'preview')
        oid=chat('yes')['order']['order_id']
        with closing(sqlite3.connect(Path(self.tmp.name)/'test.db')) as c, c: c.execute('UPDATE orders SET created=? WHERE id=?',(time.time()-10,oid))
        usual=chat('Order my usual'); self.assertEqual(usual['outcome'],'preview')
        self.assertTrue(any('dosa' in i['name'].lower() for i in usual['cart']['items']))


if __name__=='__main__': unittest.main(verbosity=2)
