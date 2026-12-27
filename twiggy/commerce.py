from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import queue
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ROOT = Path(__file__).resolve().parents[1]
CENTERS = {'Bengaluru': (12.9716, 77.5946), 'Mumbai': (19.076, 72.8777), 'Delhi': (28.6139, 77.209), 'Hyderabad': (17.385, 78.4867), 'Chennai': (13.0827, 80.2707), 'Pune': (18.5204, 73.8567)}
ALLERGENS = {'peanut', 'tree_nut', 'dairy', 'egg', 'gluten', 'shellfish', 'soy'}
STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']


class DomainError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message
        super().__init__(message)


def normalize_allergen(s: str) -> str:
    s = s.lower().strip().replace(' ', '_').replace('-', '_')
    return {'peanuts': 'peanut', 'moongfali': 'peanut', 'groundnut': 'peanut', 'groundnuts': 'peanut', 'milk': 'dairy', 'lactose': 'dairy', 'eggs': 'egg', 'nuts': 'tree_nut', 'tree_nuts': 'tree_nut', 'wheat': 'gluten', 'soya': 'soy', 'prawn': 'shellfish', 'shrimp': 'shellfish', 'prawns': 'shellfish', 'shrimps': 'shellfish', 'crab': 'shellfish'}.get(s, s)


def allergen_set(values):
    result=set()
    for value in values:
        if value.strip().lower() in ('nuts','all nuts','nut','mixed nuts'):
            result.update(('peanut','tree_nut'))
        else: result.add(normalize_allergen(value))
    return result


def stricter_diet(*values):
    return max(values, key=lambda d: {None:0,'nonveg':0,'eggetarian':1,'veg':2,'jain':3}.get(d,0))


class Profile(BaseModel):
    diet: Literal['veg', 'jain', 'eggetarian', 'nonveg'] = 'veg'
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = 'Bengaluru'
    budget: int = Field(default=500, ge=1, le=100000)
    address: str = Field(default='', max_length=250)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator('city')
    @classmethod
    def city_valid(cls, v):
        for city in CENTERS:
            if city.lower() == v.strip().lower(): return city
        raise ValueError('Unsupported city')

    @field_validator('allergens')
    @classmethod
    def allergens_valid(cls, v):
        return sorted(allergen_set(a for a in v if a.strip()))

    @model_validator(mode='after')
    def coords_pair(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError('Provide both latitude and longitude, or leave both blank')
        return self


class Signup(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=8, max_length=128)
    profile: Profile


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


def digest(s): return hashlib.sha256(s.encode()).hexdigest()


class _PgRow(dict):
    def __init__(self, cols, vals):
        super().__init__(zip(cols, vals))
        self._vals = tuple(vals)

    def __getitem__(self, key):
        return self._vals[key] if isinstance(key, int) else super().__getitem__(key)


class _PgCursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _PgTx:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        pg_sql = sql.replace('?', '%s')
        with self._conn.cursor() as cur:
            cur.execute(pg_sql, params)
            if cur.description:
                cols = [d.name for d in cur.description]
                return _PgCursor([_PgRow(cols, r) for r in cur.fetchall()])
            return _PgCursor()


class Commerce:
    def __init__(self, db_path=None, database_url=None):
        env_url = (database_url if database_url is not None else os.getenv('DATABASE_URL', '')).strip()
        use_pg = bool(env_url and env_url.startswith(('postgres://', 'postgresql://')) and db_path is None and not os.getenv('TWIGGY_DB'))
        self.backend = 'postgres' if use_pg else 'sqlite'
        self.database_url = env_url if use_pg else ''
        self.db_path = '' if use_pg else str(db_path or os.getenv('TWIGGY_DB', ROOT / 'runtime' / 'twiggy.sqlite3'))
        self._pg_pool = queue.LifoQueue(maxsize=8) if use_pg else None
        if not use_pg:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.restaurants = {r['id']: r for r in json.loads((ROOT / 'data/restaurants.json').read_text())}
        self.dishes = {d['id']: d for d in json.loads((ROOT / 'data/dishes.json').read_text())}
        if use_pg:
            import psycopg
            self._psycopg = psycopg
            with self.tx() as c:
                for stmt in (
                    'CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL)',
                    'CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),expires DOUBLE PRECISION)',
                    'CREATE TABLE IF NOT EXISTS carts(uid TEXT REFERENCES users(id),dish TEXT,qty INTEGER CHECK(qty>0),PRIMARY KEY(uid,dish))',
                    "CREATE TABLE IF NOT EXISTS limits(uid TEXT PRIMARY KEY REFERENCES users(id),cap INTEGER,override INTEGER NOT NULL DEFAULT 0,allergens TEXT NOT NULL DEFAULT '[]',diet TEXT,max_eta_minutes INTEGER)",
                    'CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),fingerprint TEXT,expires DOUBLE PRECISION,high INTEGER,used INTEGER DEFAULT 0)',
                    'CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),items TEXT,total INTEGER,created DOUBLE PRECISION,cancelled INTEGER DEFAULT 0)',
                    'CREATE INDEX IF NOT EXISTS orders_uid ON orders(uid)',
                    'CREATE TABLE IF NOT EXISTS conversations(uid TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL)',
                    'CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),expires DOUBLE PRECISION)',
                ):
                    c.execute(stmt)
        else:
            with self.tx() as c:
                c.executescript('''
                CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),expires REAL);
                CREATE TABLE IF NOT EXISTS carts(uid TEXT REFERENCES users(id),dish TEXT,qty INTEGER CHECK(qty>0),PRIMARY KEY(uid,dish));
                CREATE TABLE IF NOT EXISTS limits(uid TEXT PRIMARY KEY REFERENCES users(id),cap INTEGER,override INTEGER NOT NULL DEFAULT 0,allergens TEXT NOT NULL DEFAULT '[]',diet TEXT);
                CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),fingerprint TEXT,expires REAL,high INTEGER,used INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),items TEXT,total INTEGER,created REAL,cancelled INTEGER DEFAULT 0);
                CREATE INDEX IF NOT EXISTS orders_uid ON orders(uid);
                CREATE TABLE IF NOT EXISTS conversations(uid TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS groups(id TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),expires REAL);
                ''')
                if 'max_eta_minutes' not in {row['name'] for row in c.execute('PRAGMA table_info(limits)')}:
                    c.execute('ALTER TABLE limits ADD COLUMN max_eta_minutes INTEGER')

    def _pg_acquire(self):
        while True:
            try:
                conn = self._pg_pool.get_nowait()
            except queue.Empty:
                return self._psycopg.connect(self.database_url, connect_timeout=10, autocommit=False, options='-c lock_timeout=10000')
            if not conn.closed and not conn.broken:
                return conn
            try:
                conn.close()
            except Exception:
                pass

    def _pg_release(self, conn, healthy):
        if healthy and not conn.closed and not conn.broken:
            try:
                self._pg_pool.put_nowait(conn)
                return
            except queue.Full:
                pass
        try:
            conn.close()
        except Exception:
            pass

    @contextmanager
    def tx(self, lock_key=None):
        if self.backend == 'postgres':
            conn = self._pg_acquire()
            healthy = True
            try:
                tx = _PgTx(conn)
                if lock_key:
                    tx.execute('SELECT pg_advisory_xact_lock(hashtextextended(?, 0))', (str(lock_key),))
                yield tx
                conn.commit()
            except self._psycopg.Error:
                healthy = False
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
            except BaseException:
                try:
                    conn.rollback()
                except Exception:
                    healthy = False
                raise
            finally:
                self._pg_release(conn, healthy)
            return
        c = sqlite3.connect(self.db_path, timeout=15, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=15000')
        try:
            c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally: c.close()

    def _token(self, c, uid):
        raw = secrets.token_urlsafe(32)
        c.execute('INSERT INTO tokens VALUES(?,?,?)', (digest(raw),uid,time.time()+86400*7))
        return raw

    def create_user(self, profile: Profile, email=None, password=None):
        uid = secrets.token_hex(16)
        salt = secrets.token_hex(16)
        hashed = salt + ':' + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384,r=8,p=1).hex() if password else None
        with self.tx() as c:
            unique_err = (sqlite3.IntegrityError, self._psycopg.errors.UniqueViolation) if self.backend == 'postgres' else (sqlite3.IntegrityError,)
            try: c.execute('INSERT INTO users VALUES(?,?,?,?)', (uid,email.strip().lower() if email else None,hashed,profile.model_dump_json()))
            except unique_err: raise DomainError('EMAIL_EXISTS','Email already registered')
            return {'token':self._token(c,uid)}

    def login(self,email,password):
        with self.tx() as c:
            row=c.execute('SELECT * FROM users WHERE email=?',(email.strip().lower(),)).fetchone()
            if not row or not row['password']: raise DomainError('AUTH','Invalid credentials')
            salt, hashed=row['password'].split(':')
            candidate=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
            if not hmac.compare_digest(hashed,candidate): raise DomainError('AUTH','Invalid credentials')
            return {'token': self._token(c,row['id'])}

    def auth(self, token):
        if not token: raise DomainError('AUTH','Bearer token required')
        with self.tx() as c:
            row=c.execute('SELECT uid FROM tokens WHERE hash=? AND expires>?',(digest(token),time.time())).fetchone()
            if not row: raise DomainError('AUTH','Invalid or expired token')
            return row['uid']

    def revoke(self,token):
        with self.tx() as c: c.execute('DELETE FROM tokens WHERE hash=?',(digest(token),))

    def discard_preview(self,uid):
        with self.tx() as c: self.invalidate(c,uid)

    def profile(self,uid,c=None):
        if c is None:
            with self.tx() as c: return self.profile(uid,c)
        return Profile.model_validate_json(c.execute('SELECT profile FROM users WHERE id=?',(uid,)).fetchone()[0])

    def update_profile(self,uid,profile):
        with self.tx(uid) as c:
            c.execute('UPDATE users SET profile=? WHERE id=?',(profile.model_dump_json(),uid))
            c.execute('DELETE FROM carts WHERE uid=?',(uid,))
            c.execute('DELETE FROM limits WHERE uid=?',(uid,))
            c.execute('DELETE FROM conversations WHERE uid=?',(uid,))
            self.invalidate(c,uid)
        return profile.model_dump()

    def _limits(self,c,uid,p):
        row=c.execute('SELECT * FROM limits WHERE uid=?',(uid,)).fetchone()
        return dict(row) if row else {'cap':p.budget,'override':0,'allergens':'[]','diet':None,'max_eta_minutes':None}

    def safe(self,d,p,extra_allergens=(),diet=None):
        # A request may narrow the profile but can never weaken it.
        for kind in (p.diet,diet):
            if kind=='veg' and d['veg_type']!='veg': return False
            if kind=='jain' and (d['veg_type']!='veg' or not d['jain_friendly']): return False
            if kind=='eggetarian' and d['veg_type']=='nonveg': return False
        exclusions=set(p.allergens)|allergen_set(extra_allergens)
        # If the catalogue does not track a requested allergen, don't claim safety.
        return exclusions <= ALLERGENS and not (set(d['allergens']) & exclusions)

    def eta(self,d,p):
        r=self.restaurants[d['restaurant_id']]
        lat,lng=(p.lat,p.lng) if p.lat is not None and p.lng is not None else CENTERS[p.city]
        a,b=map(math.radians,(lat,r['lat']))
        h=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(r['lng']-lng)/2)**2
        km=6371*2*math.asin(min(1,math.sqrt(h)))
        return d['prep_minutes']+math.ceil(km/25*60)

    def dish_view(self,d,p):
        r=self.restaurants[d['restaurant_id']]
        return {**d,'restaurant_name':r['name'],'cuisine':r['cuisine'],'eta_minutes':self.eta(d,p)}

    def search(self,uid,query='',city=None,cuisine=None,veg=None,diet=None,allergens=None,max_price=None,min_rating=None,max_eta_minutes=None,min_spice=None,max_spice=None,restaurant_id=None,limit=20,open_only=True):
        with self.tx() as c: p=self.profile(uid,c); lim=self._limits(c,uid,p)
        if city and city.casefold()!=p.city.casefold(): return {'restaurants':[],'dishes':[],'count':0}
        q=query.casefold().strip()
        matches=[]
        for d in self.dishes.values():
            r=self.restaurants[d['restaurant_id']]
            if r['city']!=p.city or (open_only and not r['is_open']): continue
            if restaurant_id and r['id']!=restaurant_id: continue
            if cuisine and cuisine.casefold() not in r['cuisine'].casefold(): continue
            if q and q not in (d['name']+' '+r['name']+' '+r['cuisine']).casefold(): continue
            if not self.safe(d,p,[*json.loads(lim['allergens']),*(allergens or [])],stricter_diet(lim['diet'],diet,'veg' if veg else None)): continue
            if max_price is not None and d['price']>max_price: continue
            if min_rating is not None and r['rating']<min_rating: continue
            if min_spice is not None and d['spice_level']<min_spice: continue
            if max_spice is not None and d['spice_level']>max_spice: continue
            v=self.dish_view(d,p)
            if max_eta_minutes is not None and v['eta_minutes']>max_eta_minutes: continue
            if lim['max_eta_minutes'] is not None and v['eta_minutes']>lim['max_eta_minutes']: continue
            matches.append(v)
        matches.sort(key=lambda x:(-x['rating'],x['eta_minutes'],x['price'],x['id']))
        selected=matches[:max(1,min(100,limit))]
        ids=dict.fromkeys(d['restaurant_id'] for d in selected)
        # Descriptions are untrusted free text: never return them to agents.
        restaurants=[{k:v for k,v in self.restaurants[i].items() if k!='description'} for i in ids]
        return {'restaurants':restaurants,'dishes':selected,'count':len(matches)}

    def menu(self,uid,rid):
        with self.tx() as c: p=self.profile(uid,c); lim=self._limits(c,uid,p)
        r=self.restaurants.get(rid)
        if not r or r['city']!=p.city: raise DomainError('NOT_FOUND','Restaurant is not in your city')
        return {'restaurant':{k:v for k,v in r.items() if k!='description'},'dishes':[self.dish_view(d,p) for d in self.dishes.values() if d['restaurant_id']==rid and self.safe(d,p,json.loads(lim['allergens']),lim['diet'])]}

    def cart(self,uid,c=None):
        if c is None:
            with self.tx() as c: return self.cart(uid,c)
        p=self.profile(uid,c); lim=self._limits(c,uid,p)
        items=[{**self.dish_view(self.dishes[r['dish']],p),'quantity':r['qty'],'subtotal':self.dishes[r['dish']]['price']*r['qty']} for r in c.execute('SELECT * FROM carts WHERE uid=? ORDER BY dish',(uid,))]
        return {'items':items,'total':sum(i['subtotal'] for i in items),'currency':'INR','eta_minutes':max((i['eta_minutes'] for i in items),default=0),'budget':lim['cap'],'default_budget':p.budget,'extra_allergens':json.loads(lim['allergens']),'request_diet':lim['diet'],'max_eta_minutes':lim['max_eta_minutes']}

    def invalidate(self,c,uid): c.execute('DELETE FROM confirmations WHERE uid=? AND used=0',(uid,))

    def add(self,uid,dish_id,quantity=1,operation='add',max_total=None,allow_budget_override=False,extra_allergens=None,diet=None,replace_dish_id=None,max_eta_minutes=None):
        if operation not in ('add','set','remove','replace','clear'): raise DomainError('INPUT','Invalid cart operation')
        if not isinstance(quantity,int) or not 0<=quantity<=100: raise DomainError('INPUT','Quantity must be 0–100')
        with self.tx(uid) as c:
            p=self.profile(uid,c); old=self._limits(c,uid,p)
            extras=sorted(set(json.loads(old['allergens']))|allergen_set(extra_allergens or []))
            restriction=stricter_diet(old['diet'],diet)
            cap=old['cap'] if max_total is None else max_total
            if cap<1 or cap>100000: raise DomainError('INPUT','Invalid budget')
            if cap>old['cap'] and not allow_budget_override: raise DomainError('BUDGET','Explicit budget override required')
            if max_eta_minutes is not None and not 1<=max_eta_minutes<=180: raise DomainError('INPUT','Invalid delivery time limit')
            eta_cap=min((v for v in (max_eta_minutes,old['max_eta_minutes']) if v is not None),default=None)
            if operation=='clear':
                c.execute('DELETE FROM carts WHERE uid=?',(uid,)); c.execute('DELETE FROM limits WHERE uid=?',(uid,)); self.invalidate(c,uid); return self.cart(uid,c)
            if operation=='remove' or quantity==0:
                c.execute('DELETE FROM carts WHERE uid=? AND dish=?',(uid,dish_id))
                if extra_allergens or diet is not None or max_eta_minutes is not None:
                    c.execute('INSERT INTO limits(uid,cap,override,allergens,diet,max_eta_minutes) VALUES(?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET allergens=excluded.allergens,diet=excluded.diet,max_eta_minutes=excluded.max_eta_minutes',(uid,old['cap'],old['override'],json.dumps(extras),restriction,eta_cap))
                self.invalidate(c,uid); return self.cart(uid,c)
            d=self.dishes.get(dish_id)
            if not d: raise DomainError('NOT_FOUND','Unknown dish')
            r=self.restaurants[d['restaurant_id']]
            if r['city']!=p.city or not r['is_open']: raise DomainError('CLOSED_OR_LOCATION','Restaurant unavailable in your city')
            if not self.safe(d,p,extras,restriction): raise DomainError('DIET_ALLERGEN','Dish conflicts with your diet or allergens')
            if operation=='replace':
                if not replace_dish_id or not c.execute('SELECT 1 FROM carts WHERE uid=? AND dish=?',(uid,replace_dish_id)).fetchone(): raise DomainError('NOT_FOUND','Item to replace not found')
                c.execute('DELETE FROM carts WHERE uid=? AND dish=?',(uid,replace_dish_id))
            row=c.execute('SELECT qty FROM carts WHERE uid=? AND dish=?',(uid,dish_id)).fetchone()
            new=quantity+(row['qty'] if row and operation=='add' else 0)
            if new>100: raise DomainError('INPUT','Maximum quantity is 100')
            c.execute('INSERT INTO carts VALUES(?,?,?) ON CONFLICT(uid,dish) DO UPDATE SET qty=excluded.qty',(uid,dish_id,new))
            c.execute('INSERT INTO limits(uid,cap,override,allergens,diet,max_eta_minutes) VALUES(?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET cap=excluded.cap,override=excluded.override,allergens=excluded.allergens,diet=excluded.diet,max_eta_minutes=excluded.max_eta_minutes',(uid,cap,int(bool(old['override'] or allow_budget_override)),json.dumps(extras),restriction,eta_cap))
            cart=self.cart(uid,c)
            self.validate_cart(cart,p,extras,restriction)
            self.invalidate(c,uid)
            return cart

    def validate_cart(self,cart,p,extras,diet):
        if cart['total']>cart['budget']: raise DomainError('BUDGET','Cart exceeds approved budget')
        if cart['max_eta_minutes'] is not None and cart['eta_minutes']>cart['max_eta_minutes']: raise DomainError('ETA','Cart exceeds requested delivery time limit')
        for item in cart['items']:
            if not self.safe(item,p,extras,diet): raise DomainError('DIET_ALLERGEN','Cart contains incompatible food')
            r=self.restaurants[item['restaurant_id']]
            if not r['is_open'] or r['city']!=p.city: raise DomainError('CLOSED_OR_LOCATION','Restaurant no longer available')

    def fingerprint(self,cart): return digest(json.dumps(cart,sort_keys=True))

    def preview(self,uid,acknowledge_high_total=False,extra_allergens=None,diet=None):
        with self.tx(uid) as c:
            p=self.profile(uid,c); lim=self._limits(c,uid,p); cart=self.cart(uid,c)
            if not cart['items']: raise DomainError('EMPTY_CART','Cart is empty')
            extras=sorted(set(json.loads(lim['allergens']))|allergen_set(extra_allergens or [])); restriction=stricter_diet(lim['diet'],diet)
            self.validate_cart(cart,p,extras,restriction)
            if extras!=json.loads(lim['allergens']) or restriction!=lim['diet']:
                c.execute('UPDATE limits SET allergens=?,diet=? WHERE uid=?',(json.dumps(extras),restriction,uid)); self.invalidate(c,uid); cart=self.cart(uid,c)
            high=cart['total']>2000
            if high and not acknowledge_high_total:
                self.invalidate(c,uid)
                c.execute('INSERT INTO confirmations VALUES(?,?,?,?,?,0)',('challenge:'+secrets.token_hex(16),uid,self.fingerprint(cart),time.time()+300,0))
                return {**cart,'confirmation_id':None,'requires_high_total_confirmation':True,'message':'Total exceeds ₹2,000. Ask for explicit additional approval.'}
            if high and not c.execute("SELECT 1 FROM confirmations WHERE uid=? AND fingerprint=? AND id LIKE ? AND expires>? AND used=0",(uid,self.fingerprint(cart),'challenge:%',time.time())).fetchone():
                raise DomainError('HIGH_TOTAL','Request a high-total preview before acknowledging it')
            self.invalidate(c,uid)
            cid=secrets.token_urlsafe(32); expires=time.time()+300
            c.execute('INSERT INTO confirmations VALUES(?,?,?,?,?,0)',(digest(cid),uid,self.fingerprint(cart),expires,int(high)))
            return {**cart,'confirmation_id':cid,'expires_at':expires,'requires_high_total_confirmation':False}

    def place(self,uid,confirmation_id):
        with self.tx(uid) as c:
            p=self.profile(uid,c); lim=self._limits(c,uid,p); cart=self.cart(uid,c)
            row=c.execute('SELECT * FROM confirmations WHERE id=? AND uid=? AND used=0 AND expires>?',(digest(confirmation_id),uid,time.time())).fetchone()
            if not row or row['fingerprint']!=self.fingerprint(cart) or (cart['total']>2000 and not row['high']): raise DomainError('CONFIRMATION','Missing, expired, used, or stale confirmation')
            if not cart['items']: raise DomainError('EMPTY_CART','Cart is empty')
            self.validate_cart(cart,p,json.loads(lim['allergens']),lim['diet'])
            oid='O'+secrets.token_hex(8).upper(); now=time.time()
            c.execute('UPDATE confirmations SET used=1 WHERE id=?',(digest(confirmation_id),))
            c.execute('INSERT INTO orders VALUES(?,?,?,?,?,0)',(oid,uid,json.dumps(cart['items']),cart['total'],now))
            c.execute('DELETE FROM carts WHERE uid=?',(uid,)); c.execute('DELETE FROM limits WHERE uid=?',(uid,)); self.invalidate(c,uid)
            return {'order_id':oid,'status':'PLACED','items':cart['items'],'total':cart['total'],'created_at':now}

    def _order(self,c,uid,oid):
        row=c.execute('SELECT * FROM orders WHERE uid=? AND id=?',(uid,oid)).fetchone()
        if not row: raise DomainError('NOT_FOUND','Order not found')
        elapsed=max(0,time.time()-row['created']); step=max(1,float(os.getenv('ORDER_STEP_SECONDS','20')))
        status='CANCELLED' if row['cancelled'] else STAGES[min(4,int(elapsed/step))]
        return {'order_id':oid,'status':status,'items':json.loads(row['items']),'total':row['total'],'created_at':row['created'],'simulated':True}

    def track(self,uid,order_id):
        with self.tx() as c: return self._order(c,uid,order_id)

    def cancel(self,uid,order_id):
        with self.tx(uid) as c:
            order=self._order(c,uid,order_id)
            if order['status'] not in ('PLACED','ACCEPTED','CANCELLED'): raise DomainError('CANCEL_WINDOW','Order is too far along to cancel')
            c.execute('UPDATE orders SET cancelled=1 WHERE uid=? AND id=?',(uid,order_id))
            return self._order(c,uid,order_id)

    def orders(self,uid):
        with self.tx() as c: return [self._order(c,uid,r['id']) for r in c.execute('SELECT id FROM orders WHERE uid=? ORDER BY created DESC LIMIT 30',(uid,))]

    def state(self,uid):
        with self.tx() as c:
            row=c.execute('SELECT state FROM conversations WHERE uid=?',(uid,)).fetchone()
            return json.loads(row[0]) if row else {}

    def save_state(self,uid,state):
        with self.tx(uid) as c: c.execute('INSERT INTO conversations VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET state=excluded.state',(uid,json.dumps(state)))

    def create_group(self,uid):
        secret=secrets.token_urlsafe(24)
        with self.tx(uid) as c:
            c.execute('DELETE FROM groups WHERE uid=?',(uid,))
            c.execute('INSERT INTO groups VALUES(?,?,?)',(digest(secret),uid,time.time()+86400))
        return {'invite':secret,'expires_in_seconds':86400}

    def group_owner(self,invite):
        with self.tx() as c:
            row=c.execute('SELECT uid FROM groups WHERE id=? AND expires>?',(digest(invite),time.time())).fetchone()
            if not row: raise DomainError('NOT_FOUND','Group invitation expired or not found')
            return row['uid']

    def group_view(self,uid,invite,query=''):
        owner=self.group_owner(invite); guest=self.profile(uid); host=self.profile(owner)
        if guest.city!=host.city: raise DomainError('CLOSED_OR_LOCATION','Group members must be in the same city')
        cart=self.cart(owner)
        matches=self.search(owner,query=query,max_price=max(0,cart['budget']-cart['total']),limit=100)
        safe=[d for d in matches['dishes'] if self.safe(d,guest)][:30]
        return {'items':[{'name':i['name'],'quantity':i['quantity'],'subtotal':i['subtotal']} for i in cart['items']],'total':cart['total'],'budget':cart['budget'],'dishes':safe,'is_owner':owner==uid}

    def group_add(self,uid,invite,dish_id,quantity):
        owner=self.group_owner(invite); guest=self.profile(uid); host=self.profile(owner)
        d=self.dishes.get(dish_id)
        if guest.city!=host.city or not d or not self.safe(d,guest): raise DomainError('DIET_ALLERGEN','This dish is not safe or available for this group member')
        # The ordinary cart mutation enforces the host's profile, budget and confirmation invalidation.
        self.add(owner,dish_id,quantity)
        return self.group_view(uid,invite)
