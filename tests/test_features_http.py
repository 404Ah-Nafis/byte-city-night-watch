"""Independent measured timeline. Expected numbers below are hand calculations."""
import tempfile
from pathlib import Path
from unittest import TestCase
from tests.test_english import SUBJECTS
from tests.wire import ACK, Client, Service, check, event, money, rule, rules, start


class HistoryHTTP(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.service = Service(Path(cls.temp.name)/'features.sqlite')
        cls.service.start()
        cls.client = Client(f'http://127.0.0.1:{cls.service.port}')

    @classmethod
    def tearDownClass(cls):
        cls.service.close()
        cls.temp.cleanup()

    def test_complete_table_after_update(self):
        for probe in ('TRANSFER','CARD_TXN','MFS_CASHOUT'):
            with self.subTest(probe=probe):
                self.timeline(probe)

    def timeline(self, probe):
        sid = 'indices-'+probe
        send = self.client.request
        check(send(start(sid,balance=100000)), 200, ACK)
        known = dict(account_id='X-Y', name='Payee', bank='Other', first_seen='2026-12-08')
        rows=[
            (-7200,'CARD_TXN',dict(amount=9000)), (-5400,'TRANSFER',dict(amount=800)),
            (-3600,'TRANSFER',dict(who='B',amount=10000,counterparty=known)),
            (-3599,'LOGIN',{}), (-2700,'LOGIN',{}), (-2100,'MFS_CASHOUT',dict(amount=4000)),
            (-1800,'CARD_TXN',dict(amount=90)), (-1500,'LOGIN',{}), (-1200,'BILL_PAY',dict(amount=50)),
            (-900,'TRANSFER',dict(amount=12000,counterparty=known,memo='Desk')),
            (-600,'MFS_CASHOUT',dict(amount=220,agent_id='second')),
            (-540,'CARD_TXN',dict(amount=100)), (-420,'LOGIN',dict(who='B',success=True)),
            (-360,'PASSWORD_RESET',{}), (-300,'DEVICE_CHANGE',{}),(-240,'SIM_SWAP',{}),
            (-180,'LOGIN',dict(success=True,device_id='d3')),(-120,'BENEFICIARY_ADD',{}),
            (-95,'ANALYST_VERDICT',dict(ref_seq=4,verdict='FRAUD'))]
        for seq,(sec,kind,fields) in enumerate(rows,2):
            r=send(event(sid,seq,kind,sec=sec,**fields))
            self.assertEqual(r[0],200,r)
        # Each branch reads one feature. A false amount leaf keeps risk outcomes constant.
        entries=[rule(key,'If both the amount is less than 0 and '+subject+' is missing or null, hold it as card testing and keep checking the rest.')
                 for key,subject in SUBJECTS.items()]
        check(send(event(sid,21,'RULES_UPDATE',sec=-60,rules=rules(*entries))),200,ACK)
        card = probe=='CARD_TXN'
        transfer = probe=='TRANSFER'
        cash = probe=='MFS_CASHOUT'
        size = 10001 if card else 500
        ans = {
            'agents_90m':3 if cash else 2,'bills_20m':1,'cash_count_60m':2,'cashouts_10m':1,'cash_max_45m':4000,
            'card_30m':2,'card_cnt_5m':0,'card_count_10m':1,'card_max_120m':10001,'card_max_30m':100,
            'card_txn_15m':1,'small_card_10m':1,'cp_senders_30m':1,'cust_amt_60m':12000,
            'dev_big_60m':2,'dev_fail_30m':1,'dev_people_60m':2,'devices_60m':2,'failed_25m':1,
            'failed_logins_20m':0,'failed_logins_30m':1,'failed_logins_45m':2,'failed_logins_60m':3,
            'last_memo':'Desk','last_out_memo':None,'last_reset_method':'Desk','mins_since_device_change':5,
            'mins_since_fail':25,'mins_since_login':3,'mins_since_out':9,'mins_since_reset':6,'mins_since_sim_swap':4,
            'new_device':'d2','out_cnt_60m':6,'out_count_10m':2,'out_count_15m':3,'out_count_20m':4,
            'out_count_25m':4,'out_count_30m':5,'out_new_sum_90m':800,'out_sum_30m_inc':12460+size,
            'out_sum_15m':12320,'out_sum_30m':12460,'out_sum_60m':16460,'out_sum_90m':17260,
            'payers_60m':2,'senders_15m':1,'senders_to_cp_60m':2,'tr_max_60m':12000,
        }
        if not card:
            for key in ('card_30m','card_cnt_5m','card_count_10m','card_max_120m','card_max_30m','card_txn_15m','small_card_10m'):
                ans[key]=None
        if not transfer:
            for key in ('cp_senders_30m','payers_60m','senders_15m','senders_to_cp_60m','dev_big_60m','dev_fail_30m','dev_people_60m'):
                ans[key]=None
        expected={'f.'+k:v for k,v in ans.items()}
        expected.update({
            'account.balance':73740, 'txn.hour':21, 'txn.amount_pct_of_monthly_avg':size*100//300,
            'txn.geo_is_home':None if card else True,'counterparty.is_new':False if transfer else None,
            'counterparty.first_seen_days':2 if transfer else None, 'counterparty.confirmed_fraud':True if transfer else None,
            'counterparty.mins_since_beneficiary_add':2 if transfer else None})
        fields = dict(counterparty=known) if transfer else dict(agent_id='third') if cash else {}
        check(send(event(sid,22,probe,sec=0,amount=size,**fields)),200,money('APPROVE',73740-size,facts=expected))
