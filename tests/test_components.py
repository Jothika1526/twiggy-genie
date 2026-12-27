"""Pure component tests including provider response fixtures, without external calls."""
import os
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from twiggy.security import FixedWindowLimiter
from twiggy.recommendations import weather,CACHE,recommendation_context
from twiggy.commerce import Profile


class ComponentTests(unittest.TestCase):
    def test_limiter_reset_and_capacity(self):
        now=[0.0]; limiter=FixedWindowLimiter(window=60,max_keys=2,clock=lambda:now[0])
        self.assertTrue(limiter.allow('a',2)); self.assertTrue(limiter.allow('a',2)); self.assertFalse(limiter.allow('a',2)); self.assertTrue(limiter.allow('b',1)); self.assertFalse(limiter.allow('c',1)); now[0]=60; self.assertTrue(limiter.allow('c',1)); self.assertTrue(limiter.allow('a',2))

    def test_weather_response_cache_and_fallback(self):
        CACHE.clear(); calls=[]
        def fake(url,params,timeout):
            calls.append((url,params)); self.assertEqual(url,'https://api.open-meteo.com/v1/forecast'); self.assertEqual(params['latitude'],12.9716); return httpx.Response(200,request=httpx.Request('GET',url),json={'current':{'temperature_2m':26.5,'precipitation':2.1,'weather_code':61,'time':'2026-12-26T12:00'}})
        with patch.dict(os.environ,{'ENABLE_WEATHER':'true'}):
            result=weather('Bengaluru',fake); self.assertEqual(result['status'],'available'); self.assertEqual(weather('Bengaluru',fake),result); self.assertEqual(len(calls),1); context=recommendation_context(Profile(city='Bengaluru',budget=300),True); self.assertIn('street food',context['suggestion']); self.assertEqual(context['context'],'Rainy weather')
            def fail(*args,**kwargs): raise httpx.ConnectError('offline')
            self.assertEqual(weather('Delhi',fail)['status'],'unavailable')
        CACHE.clear()

    def test_llm_tool_call_provider_fallback_and_pricing(self):
        from twiggy.agent import llm_plan
        calls=[]
        def fake(url,**kwargs):
            calls.append(url)
            if 'groq.com' in url: raise httpx.ConnectError('offline')
            self.assertEqual(kwargs['headers']['x-goog-api-key'],'fixture-gemini-key'); self.assertEqual(kwargs['json']['toolConfig']['functionCallingConfig']['mode'],'ANY')
            return httpx.Response(200,request=httpx.Request('POST',url),json={'candidates':[{'content':{'parts':[{'functionCall':{'name':'plan','args':{'action':'search','query':'dosa','max_total':250}}}]}}],'usageMetadata':{'promptTokenCount':100,'candidatesTokenCount':20}})
        with patch.dict(os.environ,{'AGENT_MODE':'llm','GROQ_API_KEY':'fixture-groq-key','GEMINI_API_KEY':'fixture-gemini-key','GEMINI_INPUT_USD_PER_MTOK':'1','GEMINI_OUTPUT_USD_PER_MTOK':'2'}),patch('twiggy.agent.httpx.post',side_effect=fake):
            plan,usage,error=llm_plan('dosa'); self.assertEqual(plan.query,'dosa'); self.assertEqual(usage['provider'],'gemini'); self.assertAlmostEqual(usage['estimated_cost_usd'],0.00014); self.assertIsNone(error); self.assertEqual(len(calls),2); self.assertNotIn('fixture',json.dumps(usage))
        def groq_success(url,**kwargs):
            self.assertEqual(kwargs['json']['tool_choice']['function']['name'],'plan')
            self.assertEqual(kwargs['headers']['Authorization'],'Bearer fixture-groq-key')
            return httpx.Response(200,request=httpx.Request('POST',url),json={'choices':[{'message':{'tool_calls':[{'function':{'arguments':'{"action":"search","query":"idli"}'}}]}}],'usage':{'prompt_tokens':80,'completion_tokens':12}})
        with patch.dict(os.environ,{'AGENT_MODE':'llm','GROQ_API_KEY':'fixture-groq-key','GROQ_INPUT_USD_PER_MTOK':'1','GROQ_OUTPUT_USD_PER_MTOK':'2'}),patch('twiggy.agent.httpx.post',side_effect=groq_success):
            plan,usage,error=llm_plan('idli'); self.assertEqual(plan.query,'idli'); self.assertEqual(usage['provider'],'groq'); self.assertAlmostEqual(usage['estimated_cost_usd'],0.000104); self.assertIsNone(error)

    def test_llm_merge_sanitization_and_extraction(self):
        from twiggy.agent import Intent, _match_cart_items, _merge_llm_plan, extract
        p0, k0 = extract('a dessert under 150')
        merged = _merge_llm_plan(Intent(query='dessert', max_total=150), p0, k0)
        self.assertEqual(merged.cuisine, 'Desserts'); self.assertEqual(merged.query, '')
        p1, k1 = extract('something nice')
        merged_vague = _merge_llm_plan(Intent(query='nice'), p1, k1)
        self.assertEqual(merged_vague.query, '')
        p2, k2 = extract('show spicy food options')
        merged_browse = _merge_llm_plan(Intent(query='spicy food', min_spice=3), p2, k2)
        self.assertTrue(merged_browse.browse); self.assertEqual(merged_browse.min_spice, 4); self.assertEqual(merged_browse.query, '')
        p3, k3 = extract('I am allergic to prawns and sesame')
        self.assertIn('shellfish', p3.allergens); self.assertIn('sesame', p3.allergens)
        items = [{'id': 'D1', 'name': 'Masala Dosa'}, {'id': 'D2', 'name': 'Dal Fry'}]
        self.assertEqual([i['id'] for i in _match_cart_items(items, 'remove the dal', 'the dal')], ['D2'])
        self.assertEqual([i['id'] for i in _match_cart_items(items, 'swap the dosa for something mild')], ['D1'])

    def test_langgraph_agent_structure(self):
        from twiggy.agent import AGENT_GRAPH
        nodes = set(AGENT_GRAPH.get_graph().nodes)
        self.assertTrue({'parse_intent', 'order_action', 'execute_tools'}.issubset(nodes))

    def test_llm_multi_key_failover(self):
        from twiggy.agent import llm_plan
        tried=[]
        def fake(url,**kwargs):
            key=kwargs['headers'].get('Authorization','').replace('Bearer ','') or kwargs['headers'].get('x-goog-api-key','')
            tried.append(key)
            if key!='gem-2': return httpx.Response(429,request=httpx.Request('POST',url),json={'error':'rate limit'})
            return httpx.Response(200,request=httpx.Request('POST',url),json={'candidates':[{'content':{'parts':[{'functionCall':{'name':'plan','args':{'action':'search','query':'paneer'}}}]}}],'usageMetadata':{'promptTokenCount':10,'candidatesTokenCount':5}})
        with patch.dict(os.environ,{'AGENT_MODE':'llm','GROQ_API_KEYS':'groq-1, groq-2, groq-1','GROQ_API_KEY':'','GEMINI_API_KEYS':'gem-1,gem-2','GEMINI_API_KEY':''},clear=False),patch('twiggy.agent.httpx.post',side_effect=fake):
            plan,usage,err=llm_plan('paneer')
            self.assertEqual(plan.query,'paneer'); self.assertEqual(usage['provider'],'gemini'); self.assertIsNone(err)
            self.assertEqual(tried,['groq-1','groq-2','gem-1','gem-2'])


if __name__=='__main__': unittest.main(verbosity=2)
