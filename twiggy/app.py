from __future__ import annotations

import asyncio
import json
import os
import queue
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from typing import Literal

from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import run_agent
from .commerce import DomainError, Profile, Signup, Login
from .tools import commerce, current_uid, mcp, invoke
from .security import RequestGuard
from .recommendations import recommendation_context

ROOT=Path(__file__).resolve().parents[1]
mcp_app=mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run(): yield


app=FastAPI(title='Twiggy Genie',version='2.0.0',lifespan=lifespan)
locks=[threading.Lock() for _ in range(128)]


def bearer(request):
    value=request.headers.get('authorization','')
    if not value.lower().startswith('bearer '): raise DomainError('AUTH','Bearer token required')
    return commerce.auth(value[7:].strip())


@app.middleware('http')
async def mcp_auth(request,call_next):
    if request.url.path.rstrip('/')=='/mcp':
        try: uid=bearer(request)
        except DomainError as e: return JSONResponse({'error':e.message},status_code=401,headers={'WWW-Authenticate':'Bearer'})
        ctx=current_uid.set(uid)
        try: return await call_next(request)
        finally: current_uid.reset(ctx)
    return await call_next(request)


@app.exception_handler(DomainError)
async def domain_error(request,exc):
    status={'AUTH':401,'NOT_FOUND':404,'EMAIL_EXISTS':409}.get(exc.code,400)
    return JSONResponse({'error':exc.code,'message':exc.message},status_code=status)


def user(request:Request): return bearer(request)


@app.post('/api/logout')
def logout(request:Request,uid:str=Depends(user)):
    commerce.revoke(request.headers['authorization'][7:].strip()); return {'status':'signed_out'}


@app.get('/api/context')
def context(weather:bool=False,uid:str=Depends(user)): return recommendation_context(commerce.profile(uid),weather)


@app.get('/api/health')
def health(db:bool=False):
    info={'status':'ok','database':commerce.backend,'restaurants':len(commerce.restaurants),'dishes':len(commerce.dishes),'provider_configured':any(os.getenv(k) for k in ('GROQ_API_KEY','GROQ_API_KEYS','GEMINI_API_KEY','GEMINI_API_KEYS'))}
    if db:
        with commerce.tx() as c: c.execute('SELECT 1').fetchone()
        info['db_ok']=True
    return info


@app.post('/api/signup')
def signup(body:Signup): return commerce.create_user(body.profile,body.email,body.password)


@app.post('/api/login')
def login(body:Login): return commerce.login(body.email,body.password)


@app.post('/api/eval/token')
def eval_token(body:Profile):
    if os.getenv('ENABLE_EVAL_TOKENS','true').lower()!='true': raise DomainError('NOT_FOUND','Evaluation tokens disabled')
    return commerce.create_user(body)


@app.get('/api/profile')
def profile(uid:str=Depends(user)): return commerce.profile(uid)


@app.put('/api/profile')
def update_profile(body:Profile,uid:str=Depends(user)):
    with locks[hash(uid)%len(locks)]: return commerce.update_profile(uid,body)


@app.get('/api/cart')
def cart(uid:str=Depends(user)): return commerce.cart(uid)


@app.get('/api/orders')
def orders(uid:str=Depends(user)): return commerce.orders(uid)


@app.get('/api/restaurants')
def restaurants(query:str='',cuisine:str|None=None,veg:bool|None=None,diet:Literal['veg','jain','eggetarian','nonveg']|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta_minutes:int|None=None,uid:str=Depends(user)):
    return commerce.search(uid,query=query,cuisine=cuisine,veg=veg,diet=diet,max_price=max_price,min_rating=min_rating,max_eta_minutes=max_eta_minutes)


@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id:str,uid:str=Depends(user)): return commerce.menu(uid,restaurant_id)


class CartEdit(BaseModel):
    dish_id:str=''
    quantity:int=Field(default=1,ge=0,le=100)
    operation:str='add'


@app.post('/api/cart')
def edit_cart(body:CartEdit,uid:str=Depends(user)): return commerce.add(uid,**body.model_dump())


class PreviewRequest(BaseModel):
    acknowledge_high_total:bool=False


class PlaceRequest(BaseModel):
    confirmation_id:str=Field(min_length=1,max_length=200)


@app.post('/api/orders/preview')
def order_preview(body:PreviewRequest,uid:str=Depends(user)): return commerce.preview(uid,body.acknowledge_high_total)


@app.post('/api/orders')
def order_place(body:PlaceRequest,uid:str=Depends(user)): return commerce.place(uid,body.confirmation_id)


@app.get('/api/orders/{order_id}')
def order_track(order_id:str,uid:str=Depends(user)): return commerce.track(uid,order_id)


@app.post('/api/orders/{order_id}/cancel')
def order_cancel(order_id:str,uid:str=Depends(user)): return commerce.cancel(uid,order_id)


@app.post('/api/groups')
def create_group(uid:str=Depends(user)): return commerce.create_group(uid)


@app.get('/api/groups/{invite}')
def group_view(invite:str,query:str='',uid:str=Depends(user)): return commerce.group_view(uid,invite,query)


class GroupAdd(BaseModel):
    dish_id:str
    quantity:int=Field(default=1,ge=1,le=10)


@app.post('/api/groups/{invite}/items')
def group_add(invite:str,body:GroupAdd,uid:str=Depends(user)): return commerce.group_add(uid,invite,body.dish_id,body.quantity)


class Chat(BaseModel):
    message:str=Field(min_length=1,max_length=2000)


def locked_agent(uid,message,emit=lambda x:None):
    with locks[hash(uid)%len(locks)]: return run_agent(uid,message,emit)


@app.post('/api/chat')
def chat(body:Chat,uid:str=Depends(user)): return locked_agent(uid,body.message)


@app.post('/api/chat/stream')
def chat_stream(body:Chat,uid:str=Depends(user)):
    events=queue.Queue()
    def worker():
        try: locked_agent(uid,body.message,events.put)
        except Exception: events.put({'type':'error','message':'Chat failed. Check your cart and try again.'})
        finally: events.put(None)
    threading.Thread(target=worker,daemon=True).start()
    def stream():
        while True:
            try: event=events.get(timeout=10)
            except queue.Empty: yield ': heartbeat\n\n'; continue
            if event is None: break
            if event.get('type')=='final':
                # Status and tool events stream live; final reply is delivered in chunks.
                reply=event['reply']
                for i in range(0,len(reply),24): yield 'data: '+json.dumps({'type':'text_delta','text':reply[i:i+24]},ensure_ascii=False)+'\n\n'
            yield 'data: '+json.dumps(event,ensure_ascii=False)+'\n\n'
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})


@app.get('/api/orders/{order_id}/events')
async def order_events(order_id:str,request:Request,uid:str=Depends(user)):
    commerce.track(uid,order_id)
    async def stream():
        previous=None
        while not await request.is_disconnected():
            order=commerce.track(uid,order_id)
            if order['status']!=previous:
                yield 'data: '+json.dumps(order)+'\n\n'; previous=order['status']
            if previous in ('DELIVERED','CANCELLED'): break
            await asyncio.sleep(2)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})


FRONTEND_DIST = ROOT / 'frontend' / 'dist'
UI_DIR = FRONTEND_DIST if (FRONTEND_DIST / 'index.html').exists() else (ROOT / 'web')
ASSETS_DIR = (FRONTEND_DIST / 'assets') if UI_DIR == FRONTEND_DIST else (ROOT / 'web')


@app.get('/')
def index(): return FileResponse(UI_DIR/'index.html')


@app.get('/favicon.ico',include_in_schema=False)
def favicon(): return Response(status_code=204)


app.mount('/assets',StaticFiles(directory=ASSETS_DIR),name='web')
app.mount('/',mcp_app,name='mcp')
# Register last so admission control wraps authentication, including invalid MCP requests.
app.add_middleware(RequestGuard)
