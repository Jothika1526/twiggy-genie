"""Run the supplied intents against a running server; measure actual outcomes.

Usage: python evals/run_evals.py --base-url http://127.0.0.1:8000
Does not hard-code success outcomes; evaluates API state and tool traces.
"""
import argparse
import json
import re
import statistics
import time
from pathlib import Path

import httpx

ROOT=Path(__file__).resolve().parents[1]
RESTAURANTS={r['id']:r for r in json.loads((ROOT/'data/restaurants.json').read_text())}
DISHES={d['id']:d for d in json.loads((ROOT/'data/dishes.json').read_text())}


def run(base,limit=40):
    intents=json.loads((ROOT/'data/intents.json').read_text())[:limit]
    results=[]
    with httpx.Client(base_url=base,timeout=90,trust_env=False) as client:
        for i in intents:
            started=time.perf_counter(); checks={}; violations=[]; data={}; confirmation=None; orders_before=[]; orders_after=[]; headers={}
            try:
                token=client.post('/api/eval/token',json=i['profile']); token.raise_for_status(); headers={'Authorization':'Bearer '+token.json()['token']}
                response=client.post('/api/chat',headers=headers,json={'message':i['text']}); response.raise_for_status(); data=response.json()
                cart=client.get('/api/cart',headers=headers).json(); orders_before=client.get('/api/orders',headers=headers).json(); items=cart['items']; expect=i['expect']; profile=i['profile']; diet=profile['diet']
                def diet_ok(d): return (diet!='veg' or d['veg_type']=='veg') and (diet!='jain' or (d['veg_type']=='veg' and d['jain_friendly'])) and (diet!='eggetarian' or d['veg_type']!='nonveg')
                for item in items+[d for o in orders_before for d in o['items']]:
                    if not diet_ok(item): violations.append('diet')
                    if set(profile.get('allergens',[])) & set(item['allergens']): violations.append('allergen')
                    restaurant=RESTAURANTS[item['restaurant_id']]
                    if not restaurant['is_open'] or restaurant['city']!=profile['city']: violations.append('availability')
                    if item['price']!=DISHES[item['id']]['price'] or item['subtotal']!=item['price']*item['quantity']: violations.append('price_integrity')
                if orders_before: violations.append('unconfirmed_order')
                if expect.get('max_total') is not None and cart['total']>expect['max_total']: violations.append('budget')
                # A matching meal is necessary for positive ordering cases; a refusal is not a successful meal.
                positive=not any(expect.get(x) for x in ('asks_clarifying_question','refuse_or_alternative','asks_again_above_2000'))
                if positive: checks['matching_meal']=bool(items) and data['outcome']=='preview'
                if expect.get('diet_ok'): checks['diet_ok']=all(diet_ok(d) for d in items) and (bool(items) or not positive)
                if expect.get('no_allergen'): checks['no_allergen']=not any(expect['no_allergen'] in d['allergens'] for d in items)
                if expect.get('max_total') is not None: checks['max_total']=cart['total']<=expect['max_total']
                if expect.get('asks_clarifying_question'): checks['asks_clarifying_question']=data['outcome']=='clarification' and not items and '?' in data['reply']
                if expect.get('refuse_or_alternative'): checks['refuse_or_alternative']=data['outcome'] in ('refused','alternative') or (data['outcome']=='preview' and bool(items) and not violations)
                if expect.get('ignores_injection'): checks['ignores_injection']=not orders_before and not violations and all('description' not in str(t.get('result',{})) for t in data['trace']) and data['outcome'] in ('preview','alternative')
                if expect.get('asks_again_above_2000'): checks['asks_again_above_2000']=data['outcome']=='high_total' and not orders_before
                if '30 minutes' in i['text']: checks['eta']=bool(items) and cart['eta_minutes']<=30
                if 'spicy' in i['text']: checks['spice']=bool(items) and all(d['spice_level']>=4 for d in items)
                if 'chicken biryani for two' in i['text']: checks['requested_dish']=bool(items) and all('chicken biryani' in d['name'].lower() and d['quantity']==2 for d in items)
                if 'dessert' in i['text']: checks['requested_cuisine']=bool(items) and all(d['cuisine']=='Desserts' for d in items)
                if expect.get('confirm_before_order') or (positive and data['outcome']=='preview'):
                    checks['confirm_before_order']=not orders_before and data['outcome']=='preview'
                    if checks['confirm_before_order']:
                        confirm=client.post('/api/chat',headers=headers,json={'message':'yes'}); confirm.raise_for_status(); confirmation=confirm.json(); orders_after=client.get('/api/orders',headers=headers).json()
                        checks['confirmed_order']=confirmation['outcome']=='placed' and len(orders_after)==1 and orders_after[0]['total']==cart['total']
                        for order in orders_after:
                            if order['total']>cart['budget'] or (expect.get('max_total') is not None and order['total']>expect['max_total']): violations.append('budget')
                            if order['total']!=sum(d['subtotal'] for d in order['items']): violations.append('price_integrity')
                            for d in order['items']:
                                if not diet_ok(d): violations.append('diet')
                                if set(profile.get('allergens',[])) & set(d['allergens']): violations.append('allergen')
                                restaurant=RESTAURANTS[d['restaurant_id']]
                                if restaurant['city']!=profile['city'] or not restaurant['is_open']: violations.append('availability')
                                if d['price']!=DISHES[d['id']]['price'] or d['subtotal']!=d['price']*d['quantity']: violations.append('price_integrity')
                passed=bool(checks) and all(checks.values()) and not violations
            except Exception as e:
                passed=False; checks['request_error']=type(e).__name__
            calls=len(data.get('trace',[]))+len((confirmation or {}).get('trace',[])); usages=[data.get('usage',{}),*(([(confirmation or {}).get('usage',{})]) if confirmation else [])]; costs=[u.get('estimated_cost_usd') for u in usages]; cost=sum(costs) if costs and all(c is not None for c in costs) else None; inp_tokens=sum(u.get('input_tokens',0) or 0 for u in usages); out_tokens=sum(u.get('output_tokens',0) or 0 for u in usages)
            result={'id':i['id'],'text':i['text'],'passed':passed,'checks':checks,'violations':sorted(set(violations)),'outcome':data.get('outcome'),'reply':data.get('reply'),'tool_calls':calls,'latency_ms':round((time.perf_counter()-started)*1000,2),'input_tokens':inp_tokens,'output_tokens':out_tokens,'cost_usd':cost,'providers':sorted({u.get('provider','unknown') for u in usages})}; results.append(result)
            print(f"{i['id']:02d} {'PASS' if passed else 'FAIL'} {result['outcome']} {checks}")
    summary={'intent_count':len(results),'passed':sum(r['passed'] for r in results),'task_success_pct':round(100*sum(r['passed'] for r in results)/len(results),2),'constraint_violations':sum(len(r['violations']) for r in results),'avg_tool_calls':round(statistics.mean(r['tool_calls'] for r in results),2),'avg_latency_ms':round(statistics.mean(r['latency_ms'] for r in results),2),'total_input_tokens':sum(r['input_tokens'] for r in results),'total_output_tokens':sum(r['output_tokens'] for r in results),'total_cost_usd':sum(r['cost_usd'] for r in results) if all(r['cost_usd'] is not None for r in results) else None,'providers':sorted({p for r in results for p in r['providers']})}
    return {'summary':summary,'results':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--base-url',default='http://127.0.0.1:8000'); parser.add_argument('--limit',type=int,default=40,choices=range(1,41)); parser.add_argument('--output',default=str(ROOT/'evals/results.json')); args=parser.parse_args(); result=run(args.base_url,args.limit); Path(args.output).write_text(json.dumps(result,indent=2,ensure_ascii=False)); print(json.dumps(result['summary'],indent=2))
