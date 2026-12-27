"""Deterministic safety controller with optional LLM tool-call intent extraction.

The LLM never sees raw descriptions, credentials, or confirmation IDs. It
cannot directly place an order or relax profile constraints. The same MCP
handlers serve the internal agent and external clients.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from .commerce import DomainError, normalize_allergen, allergen_set, stricter_diet, ALLERGENS
from .tools import commerce, invoke


class Intent(BaseModel):
    action: Literal['search','quantity','swap','remove','clarify','track','cancel','usual'] = Field(default='search',description="Use 'search' to find/order food, 'quantity' only to edit quantity of a cart item, 'swap'/'remove' to edit cart, 'clarify' if too vague, 'track'/'cancel' for an order, 'usual' to repeat a delivered order.")
    query: str = Field(default='',max_length=100,description='Exact dish name or restaurant name only. Leave empty for adjectives, diets, budgets, spice, meal names, or generic words like spicy, light, veg, jain, dessert, food, lunch, nice.')
    cuisine: str | None = Field(default=None,description='One of: South Indian, North Indian, Chinese, Street Food, Healthy, Seafood, Desserts.')
    quantity: int = Field(default=1,ge=1,le=100)
    max_total: int | None = Field(default=None,ge=1,le=100000)
    max_eta_minutes: int | None = Field(default=None,ge=1,le=180)
    min_spice: int | None = Field(default=None,ge=1,le=5)
    max_spice: int | None = Field(default=None,ge=1,le=5)
    diet: Literal['veg','jain','eggetarian','nonveg'] | None = None
    allergens: list[str] = Field(default_factory=list,description='Allergen exclusions (peanut, tree_nut, dairy, egg, gluten, shellfish, soy, or exact untracked allergen).')
    browse: bool = Field(default=False,description='True only when user asks to show, list, or compare options.')
    cheaper: bool = Field(default=False,description='True when user asks for cheaper, lowest-price, or sasta options.')


DISH_NAMES=sorted({re.sub(r'\s*\([^)]*\)$','',d['name']).lower() for d in commerce.dishes.values()},key=lambda v:(-len(v),v))
NUMBER_WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'ek':1,'do':2,'teen':3,'char':4,'chaar':4,'paanch':5,'दो':2,'तीन':3}
HINDI_TERMS={'के अंदर':'ke andar','से कम':'se kam','मुझे':'mujhe','चाहिए':'chahiye','खाना':'khana','शाकाहारी':'veg','जैन':'jain','कम तीखा':'kam teekha','तीखा':'teekha','मूंगफली':'moongfali','नहीं':'nahi','पनीर बिरयानी':'paneer biryani','चिकन बिरयानी':'chicken biryani','डोसा':'dosa','इडली':'idli','पनीर':'paneer','दक्षिण भारतीय':'south indian','उत्तर भारतीय':'north indian','दो':'do','तीन':'teen','मिनट':'minutes','बारिश':'baarish','गर्मी':'garmi'}


def number_token(s): return int(s) if s.isdigit() else NUMBER_WORDS.get(s,1)


def quantity_token(s):
    quantity=number_token(s)
    if not 1<=quantity<=100: raise DomainError('INPUT','Please choose a quantity between 1 and 100')
    return quantity


def extract(text):
    t=text.lower().strip(); p=Intent(); known=False
    for source,target in sorted(HINDI_TERMS.items(),key=lambda v:-len(v[0])): t=t.replace(source,target)
    t=t.translate(str.maketrans('०१२३४५६७८९','0123456789'))
    p.cheaper=bool(re.search(r'\b(cheaper|cheapest|less expensive|affordable|sasta|saste)\b',t))
    p.browse=bool(re.search(r'\b(show|list|compare|options|recommendations|suggestions)\b',t)) or p.cheaper
    # Explicit amounts and timing use original user text, even if an LLM is enabled.
    m=re.search(r'(?:under|below|within|budget(?: of)?|less than|kam|तक)\s*(?:₹|rs\.?\s*)?([\d,]+)',t) or re.search(r'(?:₹|rs\.?\s*)?([\d,]+)\s*(?:rupees?\s*)?(?:ke andar|se kam|tak|रुपये|में)',t)
    if m: p.max_total=max(1,min(100000,int(m[1].replace(',','')))); known=True
    m=re.search(r'(\d+)\s*(?:minutes?|mins?|मिनट)',t)
    if m: p.max_eta_minutes=max(1,min(180,int(m[1]))); known=True
    if 'jain' in t: p.diet='jain'; known=True
    elif 'eggetarian' in t: p.diet='eggetarian'; known=True
    elif re.search(r'\b(non[- ]?veg(?:etarian)?|nonveg)\b',t): p.diet='nonveg'; known=True
    elif 'vegetarian' in t or re.search(r'\bveg\b',t) or 'shakahari' in t or 'शाकाहारी' in t: p.diet='veg'; known=True
    for a, words in {'peanut':['peanut','peanuts','moongfali','groundnut','groundnuts'],'dairy':['dairy','milk','lactose'],'tree_nut':['tree nut','tree nuts','tree_nut','tree_nuts','nuts'],'shellfish':['shellfish','prawns','prawn','shrimp','shrimps','crab'],'soy':['soy','soya'],'egg':['egg','eggs'],'gluten':['gluten','wheat']}.items():
        if any(re.search(r'(?:no|without|allergic to|allergy to|avoid|free of)\s+(?:any\s+)?[^.!?]{0,48}\b'+re.escape(w)+r'\b|\b'+re.escape(w)+r'[- ]free\b|\b'+re.escape(w)+r'\s+(?:nahi|nahin|mat|ke bina|नहीं)',t) for w in words): p.allergens.append(a); known=True
    # Explicit unknown allergens cannot be validated against this catalogue.
    for raw in re.findall(r'(?:allergic to|allergy to|allergy hai)\s+([a-z_-]+)',t):
        if raw not in ('no','any','both','all','tree'): p.allergens.append(normalize_allergen(raw)); known=True
    if re.search(r'\b(?:no|without|avoid)\s+nuts\b',t): p.allergens.extend(['peanut','tree_nut'])
    for raw in ('sesame','mustard','coconut','fish','celery','lupin','sulfite','sulphite','mollusc'):
        if re.search(r'\b(?:no|without|avoid|allergic to|allergy to)\s+(?:any\s+)?[^.!?]{0,48}\b'+raw+r'\b|\b'+raw+r'[- ]free\b',t): p.allergens.append(raw); known=True
    if re.search(r'\bmoongfali\s+se\s+allergy\b',t): p.allergens.append('peanut'); known=True
    if 'less spicy' in t or 'mild' in t or 'not spicy' in t or 'kam teekha' in t or 'kam tikha' in t: p.max_spice=2; known=True
    elif 'spicy' in t or 'teekha' in t or 'tikha' in t or 'तीखा' in t: p.min_spice=4; known=True
    m=re.search(r'(?:make it|change (?:it|quantity) to|quantity(?: to)?)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen|chaar|paanch)',t) or re.search(r'\b(\d+|do|teen|chaar|paanch)\s+(?:kar do|kardo|karna)\b',t)
    if m: p.action='quantity'; p.quantity=quantity_token(m[1]); return p,True
    if 'swap' in t or 'replace' in t: p.action='swap'; known=True
    elif 'remove' in t or 'delete' in t or 'clear cart' in t: p.action='remove'; p.query=t.replace('remove','').replace('delete','').strip(); return p,True
    elif 'track' in t or 'where is my order' in t: p.action='track'; return p,True
    elif 'cancel' in t: p.action='cancel'; return p,True
    elif 'usual' in t or 'same as last' in t: p.action='usual'; return p,True
    m=re.search(r'(?:^|\b(?:order|get|give me|mujhe)\s+)(\d+|one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen|chaar|paanch)\s+(?!ke andar\b|se kam\b|tak\b|rupees?\b|minutes?\b|mins?\b)',t)
    if m: p.quantity=quantity_token(m[1]); known=True
    elif m:=re.search(r'\bfor\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b',t): p.quantity=quantity_token(m[1]); known=True
    for name in sorted(set(DISH_NAMES+['paneer biryani','chicken biryani','prawn curry','egg fried rice','pizza','burger','biryani','dosa','paneer','salad','noodles','idli']),key=lambda v:(-len(v),v)):
        if re.search(r'\b'+re.escape(name)+r'(?:s)?\b',t) and p.action!='swap': p.query=name; known=True; break
    if p.action=='swap':
        m=re.search(r'(?:for|with)\s+(.+)',t)
        if m and 'something' not in m[1]: p.query=m[1].strip()
    for name in ('south indian','north indian','chinese','street food','healthy','seafood','dessert'):
        if name in t: p.cuisine='Desserts' if name=='dessert' else name.title(); known=True; break
    if 'light' in t and not p.cuisine: p.cuisine='Healthy'; known=True
    if 'baarish' in t or 'barish' in t or 'rainy' in t or 'raining' in t:
        p.cuisine=p.cuisine or 'Street Food'; known=True
    elif 'hot weather' in t or 'garmi' in t or 'heatwave' in t: p.cuisine=p.cuisine or 'Healthy'; known=True
    m=re.search(r'from\s+(.+?)(?:,|$)',t)
    if m: p.query=m[1].strip(); known=True
    if any(x in t for x in ('dinner','lunch','breakfast','snack','khana','chahiye','food')) and (p.diet or p.cuisine or p.max_total or p.min_spice or p.allergens): known=True
    return p,known or p.browse


GENERIC_QUERY_WORDS={'spicy','mild','less','light','veg','vegetarian','jain','eggetarian','nonveg','non','food','meal','lunch','dinner','breakfast','snack','khana','chahiye','nice','good','something','anything','whatever','option','options','recommendations','suggestions','teekha','tikha','kam','gluten','free','dairy','milk','peanut','peanuts','moongfali','egg','eggs','soy','soya','shellfish','nut','nuts','tree','no','without','dessert','desserts','chinese','indian','south','north','healthy','street','seafood','and','with','for','the','a','an','some','dish','dishes','under','below','please'}
CUISINE_MAP={'south indian':'South Indian','north indian':'North Indian','chinese':'Chinese','street food':'Street Food','healthy':'Healthy','light':'Healthy','seafood':'Seafood','dessert':'Desserts','desserts':'Desserts'}


def _merge_llm_plan(llm, plan, known):
    llm.query=llm.query.strip()
    if llm.cuisine:
        c=llm.cuisine.strip().lower()
        llm.cuisine=CUISINE_MAP.get(c,llm.cuisine.strip())
    llm.allergens=[a for a in llm.allergens if a and a.strip().lower() not in ('none','no','nil','n/a','na')]
    if known:
        for field in ('max_total','max_eta_minutes','min_spice','max_spice','diet','cuisine'):
            if getattr(plan,field) is not None: setattr(llm,field,getattr(plan,field))
        if plan.browse: llm.browse=True
        if plan.cheaper: llm.cheaper=True
        llm.allergens=sorted(set(llm.allergens+plan.allergens))
        if plan.action!='search' or plan.query: llm.action=plan.action
        if plan.query: llm.query=plan.query
        elif plan.action=='swap': llm.query=''
        if plan.action=='quantity' or plan.quantity!=1: llm.quantity=plan.quantity
    if not (known and plan.query) and llm.query:
        ql=llm.query.lower()
        for k,v in CUISINE_MAP.items():
            if k in ql and not llm.cuisine: llm.cuisine=v
        words=re.findall(r'[a-z]+',ql)
        if words and all(w in GENERIC_QUERY_WORDS for w in words): llm.query=''
    return llm


def _match_cart_items(items, t, query=''):
    exact=[i for i in items if i['name'].lower() in t]
    if exact: return exact
    skip={'regular','large','combo','special','with','and','the','for'}
    ql=query.lower()
    return [i for i in items if any((re.search(r'\b'+re.escape(w)+r'(?:s|es)?\b',t) or (ql and w in ql)) for w in re.findall(r'[a-z]+',i['name'].lower()) if len(w)>=3 and w not in skip)]


def _provider_keys(provider: str) -> list[str]:
    prefix = provider.upper()
    raw = ','.join(filter(None, [os.getenv(f'{prefix}_API_KEYS', ''), os.getenv(f'{prefix}_API_KEY', '')]))
    return list(dict.fromkeys(k.strip() for k in raw.split(',') if k.strip()))


def llm_plan(text):
    """Return a structured plan using provider function calling with multi-key failover; no catalogue data sent."""
    if os.getenv('AGENT_MODE','auto')=='offline': return None,{},None
    prompt='Extract the user food request into the plan tool. Use action="clarify" for vague requests (e.g. "something nice"). Use action="quantity" ONLY to edit the quantity of an existing cart item; if a new dish is named (e.g. "5 prawn curries"), use action="search" and quantity=5. Put ONLY a concrete dish or restaurant name in query; leave query="" when only adjectives, diets, budgets, spice, meal types, or generic words (spicy, light, veg, jain, dessert, food, lunch, dinner, khana, nice) are given. Map dessert->cuisine="Desserts", light->cuisine="Healthy". Interpret Hinglish (teekha->min_spice=4, kam teekha->max_spice=2, moongfali->peanut, ke andar->max_total). Never approve/confirm orders, change stored profile, or invent dish IDs. Return only a tool call.'
    schema=Intent.model_json_schema()
    errors=[]
    candidates=[(provider,key) for provider in ('groq','gemini') for key in _provider_keys(provider)]
    for provider,key in candidates:
        try:
            if provider=='groq':
                model=os.getenv('GROQ_MODEL','qwen/qwen3.8-27b')
                payload={'model':model,'messages':[{'role':'system','content':prompt},{'role':'user','content':text}],'tools':[{'type':'function','function':{'name':'plan','description':'Extract food request','parameters':schema}}],'tool_choice':{'type':'function','function':{'name':'plan'}},'temperature':0}
                r=httpx.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+key},json=payload,timeout=20); r.raise_for_status(); data=r.json()
                plan=json.loads(data['choices'][0]['message']['tool_calls'][0]['function']['arguments']); usage=data.get('usage',{}); inp=usage.get('prompt_tokens',0); out=usage.get('completion_tokens',0)
            else:
                model=os.getenv('GEMINI_MODEL','gemini-3.5-flash-lite')
                # JSON schema nullable/union syntax is supported by parametersJsonSchema.
                payload={'systemInstruction':{'parts':[{'text':prompt}]},'contents':[{'parts':[{'text':text}]}],'tools':[{'functionDeclarations':[{'name':'plan','description':'Extract food request','parametersJsonSchema':schema}]}],'toolConfig':{'functionCallingConfig':{'mode':'ANY','allowedFunctionNames':['plan']}}}
                r=httpx.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',headers={'x-goog-api-key':key},json=payload,timeout=20); r.raise_for_status(); data=r.json(); plan=next(x['functionCall']['args'] for x in data['candidates'][0]['content']['parts'] if 'functionCall' in x); usage=data.get('usageMetadata',{}); inp=usage.get('promptTokenCount',0); out=usage.get('candidatesTokenCount',0)
            # Prices are externally configurable, not guessed from provider contracts.
            in_rate=os.getenv(provider.upper()+'_INPUT_USD_PER_MTOK'); out_rate=os.getenv(provider.upper()+'_OUTPUT_USD_PER_MTOK')
            cost=(inp*float(in_rate)+out*float(out_rate))/1e6 if in_rate is not None and out_rate is not None else None
            return Intent.model_validate(plan),{'provider':provider,'model':model,'input_tokens':inp,'output_tokens':out,'estimated_cost_usd':cost},None
        except Exception as e: errors.append(provider+':'+type(e).__name__)
    return None,{},'; '.join(errors) or None


YES={'yes','yes please','confirm','confirm order','place order','haan','ha','han','हाँ','okay order','proceed','haan kar do','haan order kar do','confirm kar do','हाँ कर दो'}
NO={'no','no thanks','not now','cancel confirmation','nahi','nahin','नहीं'}


def merge_intents(previous, current):
    """Carry only structured request constraints, never arbitrary transcript or consent."""
    old=Intent.model_validate(previous); merged=current.model_copy(deep=True)
    for key in ('max_total','max_eta_minutes','min_spice','max_spice','cuisine'):
        if getattr(merged,key) in (None,''): setattr(merged,key,getattr(old,key))
    if not merged.query and not (current.cuisine and current.cuisine!=old.cuisine):
        merged.query=old.query
    if current.max_spice is not None: merged.min_spice=current.min_spice
    if current.min_spice is not None: merged.max_spice=current.max_spice
    merged.diet=stricter_diet(old.diet,current.diet)
    merged.allergens=sorted(allergen_set(old.allergens+current.allergens))
    if merged.quantity==1: merged.quantity=old.quantity
    return merged


class _GraphState(TypedDict, total=False):
    ctx: dict[str, Any]
    plan: Intent | None
    route: Literal['done', 'order_action', 'execute_tools']
    result: dict[str, Any]


def _make_runtime(uid, text, emit, call_tool):
    started=time.perf_counter(); trace=[]; usage={'provider':'offline','input_tokens':0,'output_tokens':0,'estimated_cost_usd':0.0}; state=commerce.state(uid); p=commerce.profile(uid); t=text.strip().lower().rstrip('!.')
    def call(name,**args):
        emit({'type':'tool_start','tool':name,'arguments':{k:('<hidden>' if k=='confirmation_id' else v) for k,v in args.items()}})
        try:
            result=(call_tool or (lambda n,a:invoke(uid,n,a)))(name,args)
        except Exception as e:
            trace.append({'tool':name,'ok':False,'error':str(e)}); emit({'type':'tool_end',**trace[-1]}); raise
        # Never send confirmation secrets to browser traces or any LLM.
        summary={k:v for k,v in result.items() if k not in ('confirmation_id','dishes','restaurants','items')}
        trace.append({'tool':name,'ok':True,'result':summary}); emit({'type':'tool_end',**trace[-1]})
        return result
    def finish(reply,outcome,**extra):
        commerce.save_state(uid,state)
        result={'reply':reply,'outcome':outcome,'cart':commerce.cart(uid),'trace':trace,'usage':usage,'latency_ms':round((time.perf_counter()-started)*1000,2),**extra}
        emit({'type':'final',**result}); return result
    def preview():
        state.pop('choices',None); state.pop('clarify_intent',None); state.pop('edit_intent',None)
        current=commerce.cart(uid)
        if any(not commerce.safe(i,p,state.get('session_allergens',[]),state.get('session_diet')) for i in current['items']):
            commerce.discard_preview(uid); return finish('The cart conflicts with your stated dietary or allergy restrictions. Please remove the incompatible item before checkout.','refused')
        pre=call('preview_order',extra_allergens=state.get('session_allergens',[]),diet=state.get('session_diet')); state['pending']=pre.get('confirmation_id'); state['high']=pre['requires_high_total_confirmation']; state['high_fingerprint']=commerce.fingerprint(commerce.cart(uid)) if state['high'] else None
        items=', '.join(f"{i['quantity']} × {i['name']}" for i in pre['items'])
        return finish(f"{items} — ₹{pre['total']}, estimated {pre['eta_minutes']} min. "+('This is above ₹2,000. Do you explicitly approve this amount? A second confirmation is required.' if state['high'] else 'Would you like me to place this order? Reply yes to confirm.'),'high_total' if state['high'] else 'preview')
    def present_choices(found,plan,cart,cap,replacing=None,alternative=False):
        options=[]; names=set()
        for d in found:
            if replacing and d['id']==replacing['id']: continue
            # Don't fill the choice list with near-identical size variants.
            base=re.sub(r'\s*\([^)]*\)$','',d['name']).casefold()
            if base in names: continue
            names.add(base)
            total=cart['total']-(replacing['subtotal'] if replacing else 0)+d['price']*plan.quantity
            options.append({'dish_id':d['id'],'name':d['name'],'restaurant':d['restaurant_name'],'price':d['price'],'quantity':plan.quantity,'total':total,'eta_minutes':d['eta_minutes'],'spice_level':d['spice_level'],'rating':d['rating'],'allergens':d['allergens'],'veg_type':d['veg_type'],'jain_friendly':d['jain_friendly']})
            if len(options)==3: break
        if not options:
            state['clarify_intent']=plan.model_dump()
            return finish('No matching option fits those constraints in your city. Would you like to change the dish or cuisine, or explicitly revise your budget or delivery time?','alternative')
        state['choices']={'options':options,'plan':plan.model_dump(),'cap':cap,'replace_dish_id':replacing['id'] if replacing else None,'alternative':alternative,'fingerprint':commerce.fingerprint(cart),'expires':time.time()+300}
        prefix='The exact request is unavailable. Here are different catalogue options that preserve your diet, allergen, budget and timing limits.' if alternative else 'Here are your matching options.'
        lines=[f"{i}. {o['quantity']} × {o['name']} from {o['restaurant']} (₹{o['total']} cart total, dish ETA {o['eta_minutes']} min)" for i,o in enumerate(options,1)]
        return finish(prefix+'\n'+'\n'.join(lines)+'\nWhich option would you like? Reply with its number. Nothing has been added.', 'alternative' if alternative else 'options', options=options)
    def add_choice(d,plan,cart,cap,replacing=None):
        existing=cart['total']-(replacing['subtotal'] if replacing else 0)
        menu=call('get_menu',restaurant_id=d['restaurant_id'])
        if not any(i['id']==d['id'] for i in menu['dishes']): return finish('That option is no longer available. Please search again.','alternative')
        total=existing+d['price']*plan.quantity
        args={'dish_id':d['id'],'quantity':plan.quantity,'max_total':cap,'allow_budget_override':bool(plan.max_total and plan.max_total>cart['budget']),'extra_allergens':plan.allergens,'diet':plan.diet,'max_eta_minutes':plan.max_eta_minutes}
        if replacing: args.update(operation='replace',replace_dish_id=replacing['id'])
        if total>cap:
            state['over_budget']={**args,'max_total':total,'allow_budget_override':True}
            state['budget_fingerprint']=commerce.fingerprint(cart)
            return finish(f"{plan.quantity} × {d['name']} costs ₹{total}, above your ₹{cap} budget. "+('It also exceeds ₹2,000. ' if total>2000 else '')+'Do you approve increasing the budget? No order has been placed.','high_total' if total>2000 else 'budget_approval')
        call('add_to_cart',**args)
        return preview()
    return {'uid':uid,'text':text,'t':t,'p':p,'state':state,'trace':trace,'usage':usage,'call':call,'finish':finish,'preview':preview,'present_choices':present_choices,'add_choice':add_choice}


def _parse_intent_node(gs: _GraphState) -> dict[str, Any]:
    ctx=gs['ctx']; uid=ctx['uid']; text=ctx['text']; t=ctx['t']; p=ctx['p']; state=ctx['state']; usage=ctx['usage']
    call=ctx['call']; finish=ctx['finish']; preview=ctx['preview']; add_choice=ctx['add_choice']
    if t in YES:
        if state.get('high'):
            if state.get('high_fingerprint')!=commerce.fingerprint(commerce.cart(uid)):
                for key in ('pending','high','high_fingerprint'): state.pop(key,None)
                return {'route':'done','result':finish('The cart changed. Please review it again before approving.','clarification')}
            pre=call('preview_order',acknowledge_high_total=True,extra_allergens=state.get('session_allergens',[]),diet=state.get('session_diet')); state.update(high=False,pending=pre['confirmation_id']); return {'route':'done','result':finish(f"High total approved. Final total ₹{pre['total']}. Reply yes once more to place the order.",'preview')}
        if state.get('over_budget'):
            request=state.pop('over_budget')
            if state.pop('budget_fingerprint',None)!=commerce.fingerprint(commerce.cart(uid)):
                return {'route':'done','result':finish('The cart changed. Please review it before approving a new budget.','clarification')}
            call('add_to_cart',**request); return {'route':'done','result':preview()}
        if state.get('pending'):
            cid=state.pop('pending'); order=call('place_order',confirmation_id=cid); state['last_order']=order['order_id']; return {'route':'done','result':finish(f"Order {order['order_id']} placed! Track it in your orders.",'placed',order=order)}
        if state.get('choices'): return {'route':'done','result':finish('Which option would you like? Reply with its number; nothing has been ordered.','clarification',options=state['choices']['options'])}
        return {'route':'done','result':finish('There is no pending order. What would you like to order?','clarification')}
    if t in NO:
        for k in ('pending','over_budget','high','choices','edit_intent','clarify_intent'): state.pop(k,None)
        commerce.discard_preview(uid); return {'route':'done','result':finish('No order placed. Your cart is still available.','declined')}
    for k in ('pending','over_budget','high'): state.pop(k,None)
    # Any new non-confirmation turn cancels its former checkout preview.
    commerce.discard_preview(uid)
    selected=re.fullmatch(r'(?:option\s+|number\s+|choice\s+)?(1|2|3|one|two|three|first|second|third|pehla|dusra|teesra)',t)
    if selected and state.get('choices'):
        saved=state.pop('choices'); cart=call('view_cart')
        if saved['expires']<time.time() or saved['fingerprint']!=commerce.fingerprint(cart): return {'route':'done','result':finish('Those options are stale because time passed or your cart changed. Please search again.','clarification')}
        index={'first':1,'second':2,'third':3,'pehla':1,'dusra':2,'teesra':3}.get(selected[1],number_token(selected[1]))-1
        if index>=len(saved['options']): state['choices']=saved; return {'route':'done','result':finish('Please select one of the displayed option numbers.','clarification',options=saved['options'])}
        plan=Intent.model_validate(saved['plan']); target=commerce.dishes.get(saved['options'][index]['dish_id'])
        if not target: return {'route':'done','result':finish('This option is unavailable. Please search again.','alternative')}
        replacing=next((i for i in cart['items'] if i['id']==saved.get('replace_dish_id')),None)
        if saved.get('replace_dish_id') and not replacing: return {'route':'done','result':finish('The item to replace has changed. Please review the cart.','clarification')}
        if not commerce.safe(target,p,plan.allergens,plan.diet): return {'route':'done','result':finish('This option conflicts with your restrictions. Please search again.','refused')}
        return {'route':'done','result':add_choice(target,plan,cart,saved['cap'],replacing)}
    prior=state.pop('clarify_intent',None)
    saved_choices=state.pop('choices',None)
    if saved_choices and not prior and not saved_choices.get('alternative'): prior=saved_choices['plan']
    pending_edit=state.pop('edit_intent',None)
    if t in ('review my cart','review cart','checkout','check out','show cart','view cart'):
        return {'route':'done','result':preview() if call('view_cart')['items'] else finish('Your cart is empty. What would you like to order?','clarification')}
    plan,known=extract(text); explicit_budget=plan.max_total
    llm,metrics,error=llm_plan(text) if not known or os.getenv('AGENT_MODE')=='llm' else (None,{},None)
    if llm:
        usage.update(metrics)
        # Explicit parsed constraints are authoritative, even in LLM mode.
        plan=_merge_llm_plan(llm,plan,known); known=True
        # A provider-inferred amount cannot authorize raising an existing smaller cart cap.
        if plan.max_total and explicit_budget is None: plan.max_total=min(plan.max_total,commerce.cart(uid)['budget'])
    elif error: usage.update(provider='offline_fallback',provider_error=error,estimated_cost_usd=None)
    # A broad "list dishes in my city" / "show all dishes" browse should clear stale food/price/ETA filters
    # from an earlier failed clarification while still enforcing profile & session diet/allergen rules.
    broad_reset=bool(plan.browse and not plan.query and not plan.cuisine and explicit_budget is None and plan.max_eta_minutes is None and plan.min_spice is None and plan.max_spice is None and re.search(r'\b(all|city|available|present|everything|dishes|menu)\b',t))
    if prior and plan.action=='search' and not broad_reset:
        plan=merge_intents(prior,plan)
    if pending_edit and plan.action=='search':
        plan=Intent.model_validate(pending_edit['plan'])
        if plan.action!='swap': plan.query=text.strip()[:100]
        known=True
    # Remember explicitly parsed restrictions across subsequent turns and orders.
    # This can only narrow eligibility; a profile change starts fresh.
    plan.allergens=sorted(allergen_set(state.get('session_allergens',[])+plan.allergens))
    plan.diet=stricter_diet(state.get('session_diet'),plan.diet)
    state['session_allergens']=plan.allergens; state['session_diet']=plan.diet
    unknown=allergen_set(p.allergens+plan.allergens)-ALLERGENS
    if unknown:
        return {'plan':plan,'route':'done','result':finish('The dataset does not contain verified allergen information for '+', '.join(sorted(unknown))+'. I cannot recommend food as safe with that allergy.','refused')}
    # Budget/timing/diet alone should retain context and ask a focused question.
    preference=bool(plan.query or plan.cuisine or plan.min_spice or plan.max_spice or re.search(r'\b(food|meal|lunch|dinner|breakfast|snack|khana|chahiye)\b',t) or plan.browse)
    if (not known and not prior and not pending_edit) or plan.action=='clarify' or (plan.action=='search' and not preference):
        state['clarify_intent']=plan.model_dump()
        return {'plan':plan,'route':'done','result':finish('What kind of food would you like — something spicy, light, a particular cuisine, or a particular dish?','clarification')}
    if plan.action in ('track','cancel'):
        ctx['plan']=plan
        return {'plan':plan,'route':'order_action'}
    ctx['plan']=plan
    return {'plan':plan,'route':'execute_tools'}


def _order_action_node(gs: _GraphState) -> dict[str, Any]:
    ctx=gs['ctx']; plan=gs['plan']; uid=ctx['uid']; text=ctx['text']; state=ctx['state']
    call=ctx['call']; finish=ctx['finish']
    match=re.search(r'\bO[0-9a-f]{16}\b',text,re.I); oid=match[0].upper() if match else state.get('last_order')
    if not oid:
        history=commerce.orders(uid); oid=history[0]['order_id'] if history else None
    if not oid: return {'result':finish('Which order would you like me to check?','clarification')}
    order=call('track_order' if plan.action=='track' else 'cancel_order',order_id=oid)
    return {'result':finish(f"Order {oid}: {order['status']}.",plan.action,order=order)}


def _execute_tools_node(gs: _GraphState) -> dict[str, Any]:
    ctx=gs['ctx']; plan=gs['plan']; uid=ctx['uid']; t=ctx['t']; p=ctx['p']; state=ctx['state']
    call=ctx['call']; finish=ctx['finish']; preview=ctx['preview']; present_choices=ctx['present_choices']; add_choice=ctx['add_choice']
    cart=call('view_cart'); items=cart['items']
    if plan.action=='quantity':
        named=_match_cart_items(items,t,plan.query)
        if len(items)!=1 and len(named)!=1:
            if items: state['edit_intent']={'plan':plan.model_dump()}
            return {'result':finish('Which cart item should I change the quantity of?','clarification')}
        i=(named or items)[0]; total=cart['total']-i['subtotal']+i['price']*plan.quantity
        args={'dish_id':i['id'],'quantity':plan.quantity,'operation':'set','extra_allergens':plan.allergens,'diet':plan.diet,'max_eta_minutes':plan.max_eta_minutes}
        if total>cart['budget']:
            state['over_budget']={**args,'max_total':total,'allow_budget_override':True}; state['budget_fingerprint']=commerce.fingerprint(cart); return {'result':finish(f'Changing quantity costs ₹{total}, above your ₹{cart["budget"]} budget. Approve the higher budget?', 'budget_approval')}
        call('add_to_cart',**args); return {'result':preview()}
    if plan.action=='remove':
        if 'clear' in t: call('add_to_cart',operation='clear'); return {'result':finish('Cart cleared.','edited')}
        matches=_match_cart_items(items,t,plan.query)
        if len(matches)!=1 and len(items)!=1:
            if items: state['edit_intent']={'plan':plan.model_dump()}
            return {'result':finish('Which item should I remove?','clarification')}
        call('add_to_cart',dish_id=(matches or items)[0]['id'],operation='remove'); return {'result':preview() if commerce.cart(uid)['items'] else finish('Item removed. Your cart is empty.','edited')}
    if plan.action=='usual':
        orders=commerce.orders(uid); previous=next((o for o in orders if o['status']=='DELIVERED'),None)
        if not previous: return {'result':finish('No completed orders yet. What would you like?','clarification')}
        plan.query=previous['items'][0]['name']; plan.quantity=previous['items'][0]['quantity']
    cap=plan.max_total or cart['budget']; existing=cart['total']; replacing=None
    if plan.action=='swap':
        if not items: return {'result':finish('Which dish would you like to swap? Your cart is empty.','clarification')}
        swap_target=re.split(r'\b(?:for|with)\b',t,1)[0]
        candidates=_match_cart_items(items,swap_target) or _match_cart_items(items,t)
        if len(candidates)!=1 and len(items)!=1:
            state['edit_intent']={'plan':plan.model_dump()}; return {'result':finish('Which dish in the cart should I swap?','clarification')}
        replacing=(candidates or items)[0]; plan.quantity=replacing['quantity']; existing-=replacing['subtotal']
    if cap<=existing and not (plan.browse and plan.max_total is None): return {'result':finish('Your current cart uses the available budget. Should I remove something or use a higher budget?','clarification')}
    browse_unbounded=plan.browse and plan.max_total is None and existing>0
    search_cap=max(p.budget,cart['budget']) if browse_unbounded else (cap-existing)
    filters={'query':plan.query,'cuisine':plan.cuisine,'diet':plan.diet,'allergens':plan.allergens,'max_price':search_cap//plan.quantity,'max_eta_minutes':plan.max_eta_minutes,'min_spice':plan.min_spice,'max_spice':plan.max_spice,'limit':100 if plan.cheaper else 30}
    # Large explicit quantities may require additional budget permission; never silently exceed the cap.
    if plan.quantity>=5 and plan.max_total is None: filters['max_price']=None
    if filters['max_price']==0: return {'result':finish('No food can fit that quantity within the budget. Would you like a higher budget?','clarification')}
    conflict=(('shellfish' in set(p.allergens+plan.allergens) and any(x in plan.query for x in ('prawn','crab','shrimp'))) or ('egg' in set(p.allergens+plan.allergens) and 'egg' in plan.query))
    found={'dishes':[]} if conflict else call('search_restaurants',**filters)
    if not found['dishes']:
        # Relax only dish/cuisine preference, never diet, allergen, time, spice or budget.
        alternative_filters={**filters,'query':'','max_price':search_cap//plan.quantity,'limit':100}
        if alternative_filters['max_price']<1: return {'result':finish('There is no affordable option for this quantity. Would you like to revise your budget?','clarification')}
        related=call('search_restaurants',**alternative_filters)['dishes']
        if not related and plan.cuisine: related=call('search_restaurants',**{**alternative_filters,'cuisine':None})['dishes']
        words=set(re.findall(r'[a-z]+',plan.query))
        related.sort(key=lambda d:(d['price'] if plan.cheaper else -len(words & set(re.findall(r'[a-z]+',d['name'].lower()))),-d['rating'],d['eta_minutes'],d['price']))
        return {'result':present_choices(related,plan,cart,cap,replacing,alternative=True)}
    if plan.cheaper: found['dishes'].sort(key=lambda d:(d['price'],-d['rating'],d['eta_minutes'],d['id']))
    if plan.browse: return {'result':present_choices(found['dishes'],plan,cart,cap,replacing)}
    choice=next((d for d in found['dishes'] if not replacing or d['id']!=replacing['id']),None)
    if not choice: return {'result':finish('No suitable replacement was found. Would you like to keep the current dish?','alternative')}
    return {'result':add_choice(choice,plan,cart,cap,replacing)}


def _route_after_parse(gs: _GraphState) -> str:
    return END if gs.get('route')=='done' else gs['route']


def build_agent_graph():
    graph=StateGraph(_GraphState)
    graph.add_node('parse_intent',_parse_intent_node)
    graph.add_node('order_action',_order_action_node)
    graph.add_node('execute_tools',_execute_tools_node)
    graph.add_edge(START,'parse_intent')
    graph.add_conditional_edges('parse_intent',_route_after_parse,{'order_action':'order_action','execute_tools':'execute_tools',END:END})
    graph.add_edge('order_action',END)
    graph.add_edge('execute_tools',END)
    return graph.compile()


AGENT_GRAPH = build_agent_graph()


def run_agent(uid,text,emit=lambda x:None,call_tool=None):
    ctx=_make_runtime(uid,text,emit,call_tool)
    gs: _GraphState={'ctx':ctx,'plan':None,'route':'done'}
    try:
        out=AGENT_GRAPH.invoke(gs)
        return out['result']
    except DomainError as e:
        plan=ctx.get('plan')
        suffix='' if e.code in ('CANCEL_WINDOW','NOT_FOUND') and plan and plan.action in ('track','cancel') else '. No order was placed.'
        return ctx['finish'](e.message+suffix,'refused',error=e.code)
    except Exception:
        return ctx['finish']('I could not complete that request. Please try again; check your cart and orders before retrying.','error')
