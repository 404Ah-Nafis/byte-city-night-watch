"""Tiny HTTP client, synthetic account fixtures, strict JSON assertions and timings."""
import http.client
import json
import os
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from tests.verify_http import Service

CLOCK = datetime.fromisoformat('2026-12-10T21:00:00+06:00')
ACK = {'decision':'ACK', 'reason_codes':['NONE'], 'matched_rules':[], 'actions':[]}
MONEY = {'BILL_PAY','TRANSFER','CARD_TXN','MFS_CASHOUT','REMITTANCE_IN','SALARY_CREDIT'}
ROWS = []
LOCK = threading.Lock()


def obj(value):
    if isinstance(value, dict):
        return (dict, {k:obj(v) for k,v in value.items()})
    if isinstance(value, list):
        return (list, [obj(v) for v in value])
    return (type(value), value)


class Client:
    def __init__(self, base):
        self.url = urlsplit(base.rstrip('/'))

    def request(self, body=None, *, path='/decide', method='POST', raw=False, sent=None):
        connection = http.client.HTTPSConnection if self.url.scheme == 'https' else http.client.HTTPConnection
        conn = connection(self.url.hostname, self.url.port, timeout=8)
        payload = body if raw else json.dumps(body, ensure_ascii=True).encode() if body is not None else None
        before = time.monotonic()
        try:
            conn.request(method, self.url.path + path, payload, {'Content-Type':'application/json'})
            if sent:
                sent.set()
            r = conn.getresponse()
            data = r.read()
            assert r.getheader('Content-Type').split(';')[0] == 'application/json'
            result = r.status, json.loads(data), data
        finally:
            conn.close()
        ms = (time.monotonic() - before)*1000
        with LOCK:
            ROWS.append({'ms':ms, 'status':r.status, 'method':method,
                         'session':body.get('session_id') if type(body) is dict else None})
        assert ms < 8000
        return result


def rules(*entries, default='APPROVE', reason='NONE'):
    return {'version':'rules', 'default':{'decision':default,'reason':reason}, 'rules':list(entries)}


def rule(key, text, priority=10, enabled=True):
    return dict(id=key, text=text, priority=priority, enabled=enabled)


def envelope(sid, seq, kind, sec=None, **fields):
    t = (CLOCK + timedelta(seconds=seq if sec is None else sec)).isoformat()
    return dict(session_id=sid, seq=seq, type=kind, ts=t, received_at=t, **fields)


def start(sid, policy=None, balance=1000, cap=1, gap=1500):
    accts = [dict(account_id='A-'+i,customer_id='C-'+i,balance=balance) for i in 'AB']
    cfg = dict(night_start=(CLOCK-timedelta(hours=3)).isoformat(),night_end=(CLOCK+timedelta(hours=8)).isoformat(),
               accounts=accts,hold_capacity_per_hour=cap,gap_timeout_ms=gap,rules=policy or rules())
    return envelope(sid,1,'SESSION_START',-10000,config=cfg)


def customer(i='A'):
    return dict(id='C-'+i, segment='STUDENT', age_band='18-25', account_age_days=420,
                last_active_days=5, avg_monthly_out=300, home_geo='Dhaka')


def event(sid, seq, kind, *, who='A', sec=None, **changed):
    cp = dict(account_id='X-Y', bank='Other', name='Payee', first_seen=None)
    common = {'account_id':'A-'+who, 'customer':customer(who), 'amount':10}
    details = {
        'TRANSFER':dict(rail='NPSB', device_id='d', geo='Dhaka', counterparty=cp),
        'CARD_TXN':dict(card_id='card', entry_mode='POS', merchant=dict(id='M',category='GROCERY',country='BD')),
        'MFS_CASHOUT':dict(agent_id='agent', geo='Dhaka'),
        'BILL_PAY':dict(biller_category='WATER'), 'REMITTANCE_IN':dict(source_country='JP'),
        'SALARY_CREDIT':dict(source='Company'), 'SIM_SWAP':{},
        'PASSWORD_RESET':dict(device_id='d',method='Desk'), 'DEVICE_CHANGE':dict(old_device_id='d',new_device_id='d2'),
        'LOGIN':dict(device_id='d',geo='Dhaka',success=False),
        'BENEFICIARY_ADD':dict(beneficiary={k:v for k,v in cp.items() if k!='first_seen'}),
    }
    fields = common if kind in MONEY else {'customer':customer(who)} if kind in details else {}
    fields.update(details.get(kind, {}))
    fields.update(changed)
    return envelope(sid,seq,kind,sec,**fields)


def money(decision, balance, *, reason=('NONE',), matched=(), actions=(), facts=None):
    body = dict(decision=decision, balance_after=balance, reason_codes=list(reason),
                matched_rules=list(matched), actions=list(actions))
    if facts is not None:
        body['facts']=facts
    return body


def check(response, status, expected):
    received, actual, _ = response
    assert received == status, (received, status, actual)
    body = dict(actual)
    if 'balance_after' in expected:
        explanation = body.pop('explanation', None)
        assert type(explanation) is str and explanation.strip(), actual
    assert obj(body) == obj(expected), (body, expected)
    return actual
