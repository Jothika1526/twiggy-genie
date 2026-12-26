"""Bounded, in-process admission controls for the single-worker demo."""
from __future__ import annotations

import hashlib
import os
import threading
import time

from starlette.responses import JSONResponse


class FixedWindowLimiter:
    def __init__(self,window=60,max_keys=20000,clock=time.monotonic):
        self.window=window; self.max_keys=max_keys; self.clock=clock; self.buckets={}; self.lock=threading.Lock(); self.last_sweep=0

    def allow(self,key,limit):
        now=self.clock(); window=int(now/self.window)
        with self.lock:
            if window!=self.last_sweep:
                self.buckets={k:v for k,v in self.buckets.items() if v[0]==window}; self.last_sweep=window
            old=self.buckets.get(key)
            if old is None and len(self.buckets)>=self.max_keys: return False
            count=old[1] if old else 0
            if count>=limit: return False
            self.buckets[key]=(window,count+1)
            return True


class RequestGuard:
    def __init__(self,app):
        self.app=app; self.limiter=FixedWindowLimiter(); self.max_body=int(os.getenv('MAX_REQUEST_BYTES','131072'))

    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.app(scope,receive,send)
        path=scope['path']; method=scope['method']; api=path.startswith('/api/') or path.rstrip('/')=='/mcp'
        headers=dict(scope['headers'])
        async def reject(status,message,extra=None):
            await JSONResponse({'error':message},status_code=status,headers=extra or {})(scope,receive,send)
        if api and os.getenv('RATE_LIMIT_ENABLED','true').lower()=='true':
            # The socket peer, not an arbitrary client-supplied X-Forwarded-For.
            ip=(scope.get('client') or ('unknown',0))[0]
            group='auth' if path in ('/api/signup','/api/login','/api/eval/token') else 'chat' if path.startswith('/api/chat') else 'mcp' if path.rstrip('/')=='/mcp' else 'rest'
            default={'auth':120,'chat':240,'mcp':600,'rest':2400}[group]
            limit=int(os.getenv('RATE_LIMIT_'+group.upper()+'_PER_MIN',str(default)))
            if not self.limiter.allow((group,ip),limit): return await reject(429,'Too many requests; retry shortly',{'Retry-After':'60'})
            authorization=headers.get(b'authorization',b'')
            if authorization and group in ('chat','mcp'):
                fingerprint=hashlib.sha256(authorization).hexdigest()
                if not self.limiter.allow((group,'token',fingerprint),int(os.getenv('RATE_LIMIT_TOKEN_'+group.upper()+'_PER_MIN','60' if group=='chat' else '240'))): return await reject(429,'Too many requests; retry shortly',{'Retry-After':'60'})
        if api and method in ('POST','PUT','PATCH'):
            try:
                if int(headers.get(b'content-length',b'0'))>self.max_body: return await reject(413,'Request too large')
            except ValueError: return await reject(400,'Invalid Content-Length')
            body=bytearray()
            while True:
                message=await receive()
                if message['type']=='http.disconnect': return
                chunk=message.get('body',b'')
                if len(body)+len(chunk)>self.max_body: return await reject(413,'Request too large')
                body.extend(chunk)
                if not message.get('more_body',False): break
            sent=False
            original_receive=receive
            async def replay():
                nonlocal sent
                if not sent:
                    sent=True; return {'type':'http.request','body':bytes(body),'more_body':False}
                return await original_receive()
            receive=replay
        async def secure_send(message):
            if message['type']=='http.response.start':
                response_headers=list(message.get('headers',[]))
                response_headers.extend([(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),(b'referrer-policy',b'no-referrer')])
                if api and not any(k.lower()==b'cache-control' for k,v in response_headers): response_headers.append((b'cache-control',b'no-store'))
                message={**message,'headers':response_headers}
            await send(message)
        return await self.app(scope,receive,secure_send)
