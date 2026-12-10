"""Regression probes beyond the published seven deliveries."""
import tempfile
from pathlib import Path
from unittest import TestCase

from tests.test_english import compile_clause
from tests.wire import ACK, Client, Service, check, event, money, rule, rules, start


class DeskVariants(TestCase):
    def test_enums_in_natural_lists(self):
        examples=[
            ('the type of event is one of these: a transfer, a card payment, or a bill payment','event.type','in',['TRANSFER','CARD_TXN','BILL_PAY']),
            ('the customer is aged 18 to 25','event.customer.age_band','eq','18-25'),
            ('the customer age band is one of 18 to 25 and 36 to 45','event.customer.age_band','in',['18-25','36-45']),
            ('the entry mode is one of online and at a point of sale','event.entry_mode','in',['ONLINE','POS']),
            ('the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the previous 10 minutes from this account is 2 or more','f.out_count_10m','gte',2),
            ('the sum of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) on this account in the last 30 minutes including the transaction at hand is no more than 600','f.out_sum_30m_inc','lte',600),
            ('the customer had 2 or more failed sign-ins in the previous 45 minutes','f.failed_logins_45m','gte',2),
            ('the memo of the latest transfer on this account is something other than "NPSB"','f.last_memo','neq','NPSB'),
            ('the number of small payments of 100 Taka or less made on this card in the last 10 minutes is at least 100','f.small_card_10m','gte',100),
            ('the floor percentage of the usual monthly outgoing amount represented by this payment is 40 or more','txn.amount_pct_of_monthly_avg','gte',40),
        ]
        for words,*leaf in examples:
            with self.subTest(words=words):
                self.assertEqual(compile_clause(words),('leaf',*leaf))


class BoundaryHTTP(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.s=Service(Path(cls.tmp.name)/'history.sqlite')
        cls.s.start()
        cls.send=Client(f'http://127.0.0.1:{cls.s.port}').request

    @classmethod
    def tearDownClass(cls):
        cls.s.close()
        cls.tmp.cleanup()

    def test_declines_history_duplicate_gap_and_seconds(self):
        sid='bound'
        check(self.send(start(sid)),200,ACK)
        def pay(seq,seconds,amt):
            return event(sid,seq,'BILL_PAY',amount=amt,sec=seconds)
        check(self.send(pay(2,-601,50)),200,money('APPROVE',950,facts={}))
        declined=self.send(pay(3,-600,5000))
        check(declined,200,money('DECLINE',950,reason=['INSUFFICIENT_FUNDS']))
        self.assertEqual(declined,self.send(pay(3,-600,5000)))
        check(self.send(pay(4,-500,False)),400,{'error':'INVALID_FIELD'})
        check(self.send(event(sid,4,'SIM_SWAP',sec=-119)),200,ACK)
        check(self.send(event(sid,5,'LOGIN',success=False,sec=-60)),200,ACK)
        reads=[
            ('minutes','the minutes since the customer last replaced their SIM card is at least 10'),
            ('count','the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) on this account in the past 10 minutes is at least 10'),
            ('pct','the payment as a percentage of average monthly outgoings is less than 0')]
        new=rules(*(rule(key,f'If {phrase}, decline it as card testing and keep checking the rest.') for key,phrase in reads))
        check(self.send(event(sid,6,'RULES_UPDATE',rules=new,sec=-1)),200,ACK)
        # Use a fresh profile with zero average consistently throughout this probe's own session below.
        check(self.send(pay(7,0,3)),200,money('APPROVE',947,facts={'txn.amount_pct_of_monthly_avg':1,'f.mins_since_sim_swap':1,'f.out_count_10m':1}))

    def test_midnight_zero_average_and_isolation(self):
        reads=rules(rule('calendar','If both the number of days since the customer first paid the payee is more than 4 and the amount as a percentage of monthly outgoings is more than 100, hold it as mule activity and keep checking the rest.'),
                    rule('label','If the payee is a known fraudster, decline it as mule activity and keep checking the rest.'))
        for sid in ('known-night','fresh-night'):
            check(self.send(start(sid,reads)),200,ACK)
        def transfer(sid,seq,sec):
            e=event(sid,seq,'TRANSFER',amount=7,sec=sec)
            e['customer']['avg_monthly_out']=0
            e['counterparty']['first_seen']='2026-12-10'
            return e
        expected={'counterparty.first_seen_days':0,'txn.amount_pct_of_monthly_avg':700,'counterparty.confirmed_fraud':False}
        check(self.send(transfer('known-night',2,10798)),200,money('APPROVE',993,facts=expected))
        check(self.send(event('known-night',3,'ANALYST_VERDICT',ref_seq=2,verdict='FRAUD',sec=10799)),200,ACK)
        expected=dict(expected,**{'counterparty.first_seen_days':1})
        check(self.send(transfer('fresh-night',2,10800)),200,money('APPROVE',993,facts=expected))
        expected['counterparty.confirmed_fraud']=True
        check(self.send(transfer('known-night',4,10800)),200,money('DECLINE',993,facts=expected,matched=['label'],reason=['MULE_ACTIVITY']))

    def test_cross_type_feature_inputs(self):
        sid='optional-inputs'
        check(self.send(start(sid,balance=20000)),200,ACK)
        check(self.send(event(sid,2,'LOGIN',amount=5)),200,ACK)
        check(self.send(event(sid,3,'LOGIN')),200,ACK)
        check(self.send(event(sid,4,'MFS_CASHOUT',amount=10000,device_id='d')),200,money('APPROVE',10000,facts={}))
        read=rules(rule('r','If both the combined Taka across transfers and logins for this customer in the previous 60 minutes is more than 50 and the number of transfers or MFS cash-outs on this device of at least 10000 in the previous 60 minutes is at least 10, hold it as mule activity and keep checking the rest.'))
        check(self.send(event(sid,5,'RULES_UPDATE',rules=read)),200,ACK)
        check(self.send(event(sid,6,'TRANSFER',amount=10)),200,money('APPROVE',9990,facts={'f.cust_amt_60m':5,'f.dev_big_60m':1}))


class ScopedFilters(TestCase):
    def test_inner_predicates_and_outer_comparison(self):
        examples=[
            ('the number of earlier logins on this device whose success equals false in the last 30 minutes is at least 2','f.dev_fail_30m','gte',2),
            ('the sum of amounts from transfers on this account where the date this customer first paid the payee is missing or null in the last 90 minutes is at least 300','f.out_new_sum_90m','gte',300),
            ('the event type is one of these: a device change or a password reset','event.type','in',['DEVICE_CHANGE','PASSWORD_RESET']),
            ("the transaction took place in exactly the customer's home city",'txn.geo_is_home','eq',True),
        ]
        for words,*leaf in examples:
            with self.subTest(words=words):
                self.assertEqual(compile_clause(words),('leaf',*leaf))

    def test_none_when_all_matching_reasons_are_none(self):
        from rules import assemble
        yes='If the amount is at least 1, '
        a=rule('a',yes+'approve it with no fraud reason and keep checking the rest.')
        b=rule('b',yes+'hold it as an account takeover and keep checking the rest.')
        default=dict(default='DECLINE',reason='CARD_TESTING')
        self.assertEqual(assemble(rules(a,**default)).decide({'event.amount':1})[:2],('APPROVE',['NONE']))
        self.assertEqual(assemble(rules(a,b,**default)).decide({'event.amount':1})[:2],('HOLD',['ACCOUNT_TAKEOVER']))
