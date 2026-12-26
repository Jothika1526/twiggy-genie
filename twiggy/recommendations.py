"""Time-of-day and optional city-level weather suggestions, not order actions."""
import datetime as dt
import os
import threading
import time

import httpx

from .commerce import CENTERS

CACHE={}; LOCK=threading.Lock()


def weather(city,fetch=httpx.get):
    if os.getenv('ENABLE_WEATHER','false').lower()!='true': return {'status':'disabled'}
    now=time.monotonic()
    with LOCK:
        cached=CACHE.get(city)
        if cached and cached[0]>now: return cached[1].copy()
    lat,lng=CENTERS[city]
    try:
        response=fetch('https://api.open-meteo.com/v1/forecast',params={'latitude':lat,'longitude':lng,'current':'temperature_2m,precipitation,weather_code','timezone':'Asia/Kolkata'},timeout=3)
        response.raise_for_status(); current=response.json()['current']
        result={'status':'available','temperature_c':float(current['temperature_2m']),'precipitation_mm':float(current['precipitation']),'weather_code':int(current['weather_code']),'observed_at':str(current['time']),'source':'Open-Meteo city-center model estimate'}
        ttl=600
    except (httpx.HTTPError,ValueError,TypeError,KeyError,ImportError):
        result={'status':'unavailable'}; ttl=60
    with LOCK: CACHE[city]=(now+ttl,result)
    return result.copy()


def recommendation_context(profile,include_weather=False):
    hour=dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30))).hour
    meal='breakfast' if hour<11 else 'lunch' if hour<16 else 'snack' if hour<19 else 'dinner'
    w=weather(profile.city) if include_weather else {'status':'not_requested'}
    budget=min(profile.budget,300)
    if w['status']=='available' and (w['precipitation_mm']>0 or w['weather_code'] in (51,53,55,61,63,65,80,81,82,95,96,99)):
        context='Rainy weather'; suggestion=f'Show street food options under {budget}'
    elif w['status']=='available' and w['temperature_c']>=32:
        context='Hot weather'; suggestion=f'Show light healthy {meal} options under {budget}'
    else:
        context=f'{meal.title()} time in {profile.city}'; suggestion=f'Show light {meal} options under {budget}'
    return {'context':context,'suggestion':suggestion,'weather':w,'city':profile.city}
