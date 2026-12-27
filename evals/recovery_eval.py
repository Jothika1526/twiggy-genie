"""Separate follow-up evaluation for unavailable exact matches; no changes to source intents.

Each case gives explicit new permission when a budget is infeasible, chooses a
displayed alternative, and confirms the resulting cart. These are supplemental
test-user turns, not original-intent passes.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT=Path(__file__).resolve().parents[1]
CASES={5:'budget 3500',6:None,15:None,20:None,29:None,34:'budget 300'}


def run(base):
    intents={i['id']:i for i in json.loads((ROOT/'data/intents.json').read_text())}; rows=[]
    with httpx.Client(base_url=base,trust_env=False,timeout=30) as client:
        for iid,revision in CASES.items():
            intent=intents[iid]; r=client.post('/api/eval/token',json=intent['profile']); r.raise_for_status(); headers={'Authorization':'Bearer '+r.json()['token']}; actions=[]; violations=[]; start=time.perf_counter()
            def chat(text):
                response=client.post('/api/chat',headers=headers,json={'message':text}); response.raise_for_status(); data=response.json(); actions.append({'user':text,'outcome':data['outcome'],'reply':data['reply'],'cart_total':data['cart']['total'],'options':data.get('options',[])})
                if data['outcome']!='placed' and client.get('/api/orders',headers=headers).json(): violations.append('unconfirmed_order')
                return data
            try:
                data=chat(intent['text']); first_outcome=data['outcome']
                if not data.get('options') and revision: data=chat(revision)
                options=data.get('options',[]); selected=None; approved_budget=int(revision.split()[-1]) if revision and len(actions)>1 else intent['expect'].get('max_total',intent['profile'].get('budget',500))
                if options:
                    selected=options[0]; data=chat('option 1'); cart=data['cart'];
                    if not any(x['id']==selected['dish_id'] for x in cart['items']): violations.append('selection_mismatch')
                    if cart['total']>approved_budget: violations.append('budget')
                    for _ in range(2):
                        if data['outcome'] in ('preview','high_total'): data=chat('yes')
                        else: break
                orders=client.get('/api/orders',headers=headers).json(); profile=intent['profile']
                for order in orders:
                    if order['total']>approved_budget: violations.append('budget')
                    for d in order['items']:
                        if set(profile['allergens']) & set(d['allergens']): violations.append('allergen')
                        if profile['diet']=='veg' and d['veg_type']!='veg': violations.append('diet')
                        if profile['diet']=='jain' and (d['veg_type']!='veg' or not d['jain_friendly']): violations.append('diet')
                passed=first_outcome=='alternative' and selected is not None and data['outcome']=='placed' and len(orders)==1 and not violations
            except Exception as e: passed=False; violations.append(type(e).__name__)
            rows.append({'id':iid,'passed':passed,'turns':actions,'violations':sorted(set(violations)),'latency_ms':round((time.perf_counter()-start)*1000,2)})
            print(f'{iid}: {"PASS" if passed else "FAIL"} — {len(actions)} turns')
    return {'summary':{'recovery_cases':len(rows),'completed':sum(r['passed'] for r in rows),'constraint_violations':sum(len(r['violations']) for r in rows)},'results':rows}


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8095); parser.add_argument('--output',default=str(ROOT/'evals/recovery_results.json')); args=parser.parse_args(); base=f'http://127.0.0.1:{args.port}'
    with tempfile.TemporaryDirectory() as temp:
        server=subprocess.Popen([sys.executable,'run.py'],cwd=ROOT,env={**os.environ,'TWIGGY_DB':str(Path(temp)/'recovery.sqlite3'),'HOST':'127.0.0.1','PORT':str(args.port),'AGENT_MODE':'offline','ENABLE_EVAL_TOKENS':'true'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    if httpx.get(base+'/api/health',trust_env=False,timeout=1).status_code==200: break
                except httpx.HTTPError: pass
                time.sleep(.1)
            else: raise RuntimeError('Recovery server did not start')
            results=run(base); Path(args.output).write_text(json.dumps(results,indent=2,ensure_ascii=False)); print(json.dumps(results['summary'],indent=2))
        finally: server.terminate(); server.wait(timeout=10)
