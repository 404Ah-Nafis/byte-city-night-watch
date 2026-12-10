import copy
import json
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import TestCase

from tests.wire import ACK, Client, Service, check, event, money, rule, rules, start

HOLD = rule('reserve', 'If the amount is at least 50, hold it as card testing and keep checking the rest.')
FRAUD = rule('known', "Decline it as mule activity and freeze the account when the payee is a known fraudster. Once that matches, don't check any further rules.",1)
FREEZE = [{'type':'FREEZE','account_id':'A-A'}]
NOT_KNOWN = {'counterparty.confirmed_fraud': False}
TIME_OBS = {}


def internal(sid, seq, amount, who='A', sec=None):
    other = 'B' if who == 'A' else 'A'
    cp = dict(account_id='A-'+other, name='Peer', bank='Byte', first_seen=None)
    return event(sid,seq,'TRANSFER',who=who,sec=sec,amount=amount,rail='INTERNAL',counterparty=cp)


class BankHTTP(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.service = Service(Path(cls.temp.name)/'bank.sqlite')
        cls.service.start()
        cls.client = Client(f'http://127.0.0.1:{cls.service.port}')
        cls.send = cls.client.request

    @classmethod
    def tearDownClass(cls):
        cls.service.close()
        cls.temp.cleanup()

    def begin(self,sid,policy=None,**options):
        check(self.send(start(sid,policy,**options)),200,ACK)

    def test_health_and_validation_retry(self):
        check(self.send(path='/health', method='GET'),200,{'status':'ok'})
        sid='validation'
        self.begin(sid)
        for raw in (b'null',b'[]',b'{',b'false',b'{"x":NaN}',b'{"x":Infinity}',b'"abc"',b''):
            check(self.send(raw,raw=True),400,{'error':'MALFORMED_JSON'})
        base=event(sid,2,'TRANSFER')
        for path,value,code in [
            ('amount',None,'MISSING_FIELD'),('customer.segment',None,'MISSING_FIELD'),
            ('counterparty.first_seen','2026-02-30','INVALID_FIELD'),('customer',[],'INVALID_FIELD'),
            ('seq',True,'INVALID_FIELD'),('amount',True,'INVALID_FIELD'),('amount',0,'INVALID_FIELD'),
            ('amount',3.0,'INVALID_FIELD'),('amount','1','INVALID_FIELD'),('rail','ACH','INVALID_FIELD'),
            ('account_id','A-unknown','UNKNOWN_ACCOUNT'),('customer.id','C-B','INVALID_FIELD'),
            ('received_at','2026-01-01T00:00:00+06:00','INVALID_FIELD'),
            ('ts','2026-12-10T15:00:00Z','INVALID_FIELD'),('ts','2026-12-10T21:10:00.0+06:00','INVALID_FIELD'),
            ('type','ATM','UNKNOWN_TYPE'),('session_id','other-night','UNKNOWN_SESSION')]:
            body=copy.deepcopy(base)
            parts=path.split('.')
            target=body if len(parts)==1 else body[parts[0]]
            target[parts[-1]]=value
            check(self.send(body),400,{'error':code})
        for key in ('ts','received_at','session_id','seq','type','amount','counterparty','customer'):
            body=dict(base)
            del body[key]
            check(self.send(body),400,{'error':'MISSING_FIELD'})
        body=copy.deepcopy(base)
        del body['counterparty']['first_seen']
        check(self.send(body),400,{'error':'MISSING_FIELD'})
        check(self.send(dict(base,rail='INTERNAL')),400,{'error':'UNKNOWN_ACCOUNT'})
        check(self.send(event(sid,2,'LOGIN',success=1)),400,{'error':'INVALID_FIELD'})
        base.update({'unlisted': {'nested':['unknown',True]},'memo':None})
        check(self.send(base),200,money('APPROVE',990,facts={}))

    def test_hold_lifecycle_internal_credit_hour_and_replay(self):
        sid='holds'
        self.begin(sid,rules(HOLD),cap=1)
        held=internal(sid,2,200)
        old=self.send(held)
        check(old,200,money('HOLD',800,reason=['CARD_TESTING'],matched=['reserve'],facts={}))
        # Pending internal credit is invisible to the destination.
        check(self.send(event(sid,3,'SALARY_CREDIT',who='B',amount=1)),200,money('APPROVE',1001))
        for seq in [4,5]:
            check(self.send(event(sid,seq,'ANALYST_VERDICT',ref_seq=2,verdict='LEGIT')),200,ACK)
        check(self.send(internal(sid,6,100)),200,money('APPROVE',700,reason=['HOLD_CAPACITY_EXCEEDED'],matched=['reserve'],facts={}))
        check(self.send(event(sid,7,'REMITTANCE_IN',who='B',amount=1)),200,money('APPROVE',1302))
        check(self.send(internal(sid,8,400,sec=3600)),200,money('HOLD',300,reason=['CARD_TESTING'],matched=['reserve'],facts={}))
        for seq in (9,10):
            check(self.send(event(sid,seq,'ANALYST_VERDICT',sec=3600+seq,ref_seq=8,verdict='FRAUD')),200,ACK)
        check(self.send(event(sid,11,'REMITTANCE_IN',sec=3611,who='B',amount=1)),200,money('APPROVE',1303))
        check(self.send(event(sid,12,'SALARY_CREDIT',sec=3612,amount=1)),200,money('APPROVE',701))
        self.assertEqual(old,self.send(held))

    def test_repeated_verdict_confirmed_fraud_and_freeze(self):
        sid='recovery'
        self.begin(sid,rules(FRAUD,HOLD))
        held=internal(sid,2,200)
        first=self.send(held)
        check(first,200,money('HOLD',800,reason=['CARD_TESTING'],matched=['reserve'],facts=NOT_KNOWN))
        self.service.close(abrupt=True)
        self.service.start()
        self.assertEqual(self.send(held),first)
        check(self.send(internal(sid,3,30,who='B')),200,money('APPROVE',970,facts=NOT_KNOWN))
        check(self.send(event(sid,4,'ANALYST_VERDICT',ref_seq=2,verdict='FRAUD')),200,ACK)
        check(self.send(event(sid,5,'ANALYST_VERDICT',ref_seq=2,verdict='FRAUD')),200,ACK)
        bad=internal(sid,6,99)
        declined=self.send(bad)
        check(declined,200,money('DECLINE',1030,reason=['MULE_ACTIVITY'],matched=['known'],
                                 facts={'counterparty.confirmed_fraud':True},actions=FREEZE))
        self.service.close(abrupt=True)
        self.service.start()
        self.assertEqual(self.send(bad),declined)
        check(self.send(internal(sid,7,90000)),200,money('DECLINE',1030,reason=['ACCOUNT_FROZEN']))
        check(self.send(event(sid,8,'REMITTANCE_IN',amount=35)),200,money('APPROVE',1065))
        self.assertEqual(self.send(held),first)

    def test_sequence_deadline_pending_replays_and_mismatch(self):
        for sid,delay in [('before',1.400),('after',1.565)]:
            self.begin(sid)
            later=event(sid,3,'BILL_PAY',amount=180)
            arrived=threading.Event()
            with ThreadPoolExecutor(max_workers=4) as p:
                begin=time.monotonic()
                first=p.submit(self.send,later,sent=arrived)
                self.assertTrue(arrived.wait(1))
                time.sleep(.025)
                duplicate=p.submit(self.send,dict(reversed(list(later.items()))))
                check(self.send(dict(later,amount=181)),409,{'error':'PAYLOAD_MISMATCH'})
                self.assertFalse(first.done())
                self.assertFalse(duplicate.done())
                time.sleep(max(0,begin+delay-time.monotonic()))
                predecessor=event(sid,2,'BILL_PAY',amount=330)
                sent_ms=(time.monotonic()-begin)*1000
                second=self.send(predecessor)
                third=first.result()
                self.assertEqual(third,duplicate.result())
                if sid=='before':
                    check(second,200,money('APPROVE',670,facts={}))
                    check(third,200,money('APPROVE',490,facts={}))
                else:
                    check(second,409,{'error':'STALE_SEQ'})
                    check(third,200,money('APPROVE',820,facts={}))
                self.assertEqual(third,self.send(later))
                TIME_OBS[sid]=dict(predecessor_target_ms=delay*1000,predecessor_start_ms=round(sent_ms,2),observed_end_ms=round((time.monotonic()-begin)*1000,2))
            check(self.send(dict(later,amount=181)),409,{'error':'PAYLOAD_MISMATCH'})
        check(self.send(dict(later,amount=False)),409,{'error':'PAYLOAD_MISMATCH'})
        self.service.close(abrupt=True)
        self.service.start()
        check(self.send(event('after',2,'BILL_PAY',amount=330)),409,{'error':'STALE_SEQ'})

    def test_session_isolation_and_simultaneous_withdrawals(self):
        sessions=['burst-a','burst-b','burst-c']
        for sid,balance in zip(sessions,[700,1400,2100]):
            self.begin(sid,balance=balance)
        barrier=threading.Barrier(91)
        def submit(sid,seq):
            barrier.wait(timeout=6)
            return self.send(event(sid,seq,'BILL_PAY',amount=70))
        with ThreadPoolExecutor(max_workers=90) as p:
            calls=[(i,seq,p.submit(submit,sid,seq)) for seq in range(31,1,-1) for i,sid in enumerate(sessions,1)]
            begin=time.monotonic()
            barrier.wait(timeout=6)
            for i,seq,f in calls:
                approved=seq<=10*i+1
                bal=max(0,i*700-(seq-1)*70)
                check(f.result(),200,money('APPROVE',bal,facts={}) if approved else money('DECLINE',0,reason=['INSUFFICIENT_FUNDS']))
            TIME_OBS['burst_ms']=round((time.monotonic()-begin)*1000,2)

    def test_pending_invalid_and_replacement(self):
        sid='invalid-retry'
        self.begin(sid)
        with ThreadPoolExecutor() as p:
            sent=threading.Event()
            later=p.submit(self.send,event(sid,3,'TRANSFER',amount=40),sent=sent)
            self.assertTrue(sent.wait(1))
            check(self.send(event(sid,2,'TRANSFER',amount=-9)),400,{'error':'INVALID_FIELD'})
            self.assertFalse(later.done())
            check(self.send(event(sid,2,'TRANSFER',amount=30)),200,money('APPROVE',970,facts={}))
            check(later.result(),200,money('APPROVE',930,facts={}))

    def test_pending_update_and_post_end_replay(self):
        sid='buffered-update'
        self.begin(sid)
        with ThreadPoolExecutor() as pool:
            sent=threading.Event()
            debit=event(sid,4,'TRANSFER',amount=90)
            pending=pool.submit(self.send,debit,sent=sent)
            self.assertTrue(sent.wait(1))
            check(self.send(event(sid,2,'LOGIN')),200,ACK)
            check(self.send(event(sid,3,'RULES_UPDATE',rules=rules(HOLD))),200,ACK)
            first=pending.result()
        check(first,200,money('HOLD',910,reason=['CARD_TESTING'],matched=['reserve'],facts={}))
        check(self.send(event(sid,5,'SESSION_END')),200,ACK)
        self.assertEqual(first,self.send(debit))

    def test_gap_with_two_lost_sequences_and_late_copy(self):
        sid='lost'
        self.begin(sid)
        with ThreadPoolExecutor() as pool:
            sent=threading.Event()
            fifth=pool.submit(self.send,event(sid,5,'BILL_PAY',amount=60),sent=sent)
            self.assertTrue(sent.wait(1))
            fourth=pool.submit(self.send,event(sid,4,'BILL_PAY',amount=80))
            check(fourth.result(),200,money('APPROVE',920,facts={}))
            check(fifth.result(),200,money('APPROVE',860,facts={}))
        # Published late-copy timing starts after the dropped slot is given up.
        time.sleep(4.02)
        for seq in [2,3]:
            check(self.send(event(sid,seq,'BILL_PAY')),409,{'error':'STALE_SEQ'})
        for seq,ref in ((6,3),(7,50),(8,1)):
            check(self.send(event(sid,seq,'ANALYST_VERDICT',ref_seq=ref,verdict='FRAUD')),200,ACK)
        check(self.send(event(sid,9,'SALARY_CREDIT',amount=1)),200,money('APPROVE',861))

    def test_engine_disabled_ties_stop_freeze_and_update_422(self):
        sid='ties'
        def policy(id,action,reason,tail,enabled=True,priority=10,cond='the amount is 10 or more'):
            return rule(id,f'If {cond}, {action} it {reason} and {tail}.',priority,enabled)
        many=rules(
            policy('ä','hold','as card testing','keep checking the rest'),
            policy('A','approve','as mule activity','keep checking the rest'),
            policy('Å','decline','as an account takeover, freeze the account',"don't check any further rules"),
            policy('B','hold','as mule activity','keep checking the rest'),
            policy('c','hold','as card testing','keep checking the rest',priority=0,cond='the amount is less than 3'),
            policy('later','hold','as card testing','keep checking the rest',priority=25,cond='the available balance is at least 1'),
            policy('off','decline','as card testing, freeze the account','keep checking the rest',False,cond='the Dhaka hour equals 21'))
        self.begin(sid,many)
        invalid=event(sid,2,'RULES_UPDATE',rules=rules(rule('bad','Not a complete desk rule.')))
        first=self.send(invalid)
        check(first,422,{'error':'COMPILATION_FAILED'})
        self.assertEqual(self.send(invalid),first)
        r=self.send(event(sid,3,'BILL_PAY',amount=10))
        check(r,200,money('DECLINE',1000,reason=['MULE_ACTIVITY','ACCOUNT_TAKEOVER'],
                          matched=['A','B','Å'],actions=FREEZE,facts={'account.balance':1000}))
        check(self.send(event(sid,4,'RULES_UPDATE',rules=rules())),200,ACK)
        self.assertEqual(r,self.send(event(sid,3,'BILL_PAY',amount=10)))
        check(self.send(event(sid,5,'BILL_PAY')),200,money('DECLINE',1000,reason=['ACCOUNT_FROZEN']))
        bad=start('bad-start',rules(rule('bad','Untranslatable.'),default='HOLD',reason='CARD_TESTING'))
        fail=self.send(bad)
        check(fail,422,{'error':'COMPILATION_FAILED'})
        check(self.send(event('bad-start',2,'TRANSFER')),200,money('HOLD',990,reason=['CARD_TESTING'],facts={}))
        self.assertEqual(self.send(bad),fail)

    def test_taka_attack_continuation(self):
        sid='consequences'
        threshold=rule('large','If the amount is at least 300, decline it as an account takeover and keep checking the rest.')
        review=rule('review','If the memo equals "call", hold it as a social engineering scam and keep checking the rest.')
        self.begin(sid,rules(FRAUD,threshold,review))
        # Known labels belong exclusively to this independent oracle.
        decisions=[]
        def probe(seq,amount,fraud,expected,**fields):
            reply=self.send(event(sid,seq,'TRANSFER',amount=amount,**fields))
            check(reply,200,expected)
            decisions.append((amount,fraud,reply[1]['decision']))
        probe(2,300,True,money('DECLINE',1000,reason=['ACCOUNT_TAKEOVER'],matched=['large'],facts=NOT_KNOWN))
        probe(3,50,False,money('HOLD',950,reason=['SOCIAL_ENGINEERING_SCAM'],matched=['review'],facts=NOT_KNOWN),memo='call')
        probe(4,40,True,money('APPROVE',910,facts=NOT_KNOWN))
        check(self.send(event(sid,5,'ANALYST_VERDICT',ref_seq=4,verdict='FRAUD')),200,ACK)
        probe(6,500,True,money('DECLINE',910,reason=['MULE_ACTIVITY'],matched=['known'],facts={'counterparty.confirmed_fraud':True},actions=FREEZE))
        saved=sum((amount if fraud else -1.5*amount) for amount,fraud,d in decisions if d in ('HOLD','DECLINE'))
        self.assertEqual(saved,725)
        TIME_OBS['synthetic_saved_taka']=saved
