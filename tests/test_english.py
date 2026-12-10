"""Independent English-oracle cases. Each expected leaf is written before compilation."""
from itertools import product
from unittest import TestCase
from rules import compile_text, evaluate


def compile_clause(clause):
    return compile_text(f'When {clause}, hold it for the analysts as mule activity and keep checking the rest.')[0]


OUT = 'debits (transfers, MFS cash-outs, card payments or bill payments)'
# Each phrase can stand by itself as the subject of a condition.
SUBJECTS = {
    'f.agents_90m': 'how many different cash-out agents this account used during the past 90 minutes, this cash-out included',
    'f.bills_20m': 'the count of bills paid by this account in the preceding 20 minutes',
    'f.card_max_120m': 'the greatest charge on this card in the last 120 minutes including this payment',
    'f.card_max_30m': 'the highest charge on this card during the previous 30 minutes',
    'f.cash_count_60m': 'how many cash withdrawals through MFS this customer made during the last 60 minutes',
    'f.cash_max_45m': 'the largest MFS cash-out by this account during the previous 45 minutes',
    'f.cashouts_10m': 'how many times this account cashed out through MFS in the previous 10 minutes',
    'f.cp_senders_30m': 'how many distinct sending accounts paid the same recipient during the previous 30 minutes counting this transfer',
    'f.cust_amt_60m': 'the combined Taka across transfers and logins for this customer in the previous 60 minutes',
    'f.dev_big_60m': 'how many transfers or MFS cash-outs of at least 10000 Taka used this device during the previous 60 minutes',
    'f.dev_fail_30m': 'the count of unsuccessful sign-ins from this device in the previous 30 minutes',
    'f.dev_people_60m': 'how many distinct customers logged in or transferred from this device in the last 60 minutes',
    'f.devices_60m': 'how many distinct devices the customer used to sign in during the past 60 minutes',
    'f.last_memo': 'the note on the last transfer from the same account',
    'f.last_out_memo': 'the note on the latest transfer or MFS cash-out from this account',
    'f.last_reset_method': 'the method used the last time this customer reset their password',
    'f.mins_since_device_change': 'the whole minutes since this customer changed devices',
    'f.mins_since_fail': 'the elapsed minutes since the most recent unsuccessful login',
    'f.mins_since_login': 'the elapsed minutes since this customer last signed in successfully',
    'f.mins_since_out': f'the minutes since the last of this account’s {OUT}',
    'f.mins_since_reset': 'the minutes since this customer last reset their password',
    'f.mins_since_sim_swap': 'the minutes since the customer last replaced their SIM card',
    'f.new_device': 'the device this customer switched to in their last device change',
    'f.out_new_sum_90m': 'the combined value this account transferred in the preceding 90 minutes to recipients this customer had never paid',
    'f.out_sum_30m_inc': f'the total value of this account’s {OUT} in the past 30 minutes with this event included',
    'f.payers_60m': 'how many different sending accounts transferred funds to this payee during the preceding 60 minutes before this payment',
    'f.senders_15m': 'how many distinct accounts paid this recipient in the preceding 15 minutes with this transfer included',
    'f.senders_to_cp_60m': 'how many distinct accounts paid this recipient in the preceding 60 minutes with this transfer included',
    'f.small_card_10m': 'the count of payments on this card of no more than 100 Taka each in the last 10 minutes',
    'f.tr_max_60m': 'the greatest transfer amount from the same account in the last 60 minutes',
    'account.balance': 'the Taka still available in the account before this payment',
    'txn.hour': 'the local Dhaka hour of the transaction',
    'txn.geo_is_home': 'whether the transaction took place in the customer’s usual district',
    'txn.amount_pct_of_monthly_avg': 'the transaction amount as a percentage of normal monthly outgoings',
    'counterparty.is_new': 'whether this customer is paying the recipient for the first time',
    'counterparty.first_seen_days': 'the number of calendar days since the first payment to this payee',
    'counterparty.confirmed_fraud': 'whether analysts have identified this recipient as a fraudster',
    'counterparty.mins_since_beneficiary_add': 'how many full minutes have elapsed since this customer saved the payee as a beneficiary',
}
for w in (5, 10, 15, 30):
    key = {5:'card_cnt_5m', 10:'card_count_10m', 15:'card_txn_15m', 30:'card_30m'}[w]
    SUBJECTS['f.' + key] = f'how many payments were made using this card in the previous {w} minutes'
for w in (20, 25, 30, 45, 60):
    key = 'failed_25m' if w == 25 else f'failed_logins_{w}m'
    SUBJECTS['f.' + key] = f'how many unsuccessful sign-in attempts this customer made in the preceding {w} minutes'
for w in (10, 15, 20, 25, 30, 60):
    key = 'out_cnt_60m' if w == 60 else f'out_count_{w}m'
    SUBJECTS['f.' + key] = f'the count of {OUT} from this account during the previous {w} minutes'
for w in (15, 30, 60, 90):
    SUBJECTS[f'f.out_sum_{w}m'] = f'the combined amount of this account’s {OUT} in the preceding {w} minutes'


class English(TestCase):
    def test_feature_and_builtin_subjects(self):
        for fact, subject in SUBJECTS.items():
            with self.subTest(fact=fact):
                self.assertEqual(compile_clause(subject + ' is missing or null'), ('leaf', fact, 'is_missing', None))

    def test_audit_and_limits(self):
        cases = [
            ('the prior 10 minutes contained at least 3 payments on this card', 'f.card_count_10m', 'gte', 3),
            ('the customer’s usual city is equal to "Dhaka"', 'event.customer.home_geo', 'eq', 'Dhaka'),
            ('the rail is one of an empty list of values, which is never true', 'event.rail', 'in', []),
            ('the rail is none of an empty list of values, which is always true', 'event.rail', 'not_in', []),
            ('the age band is one of 18-25 and 36-45', 'event.customer.age_band', 'in', ['18-25','36-45']),
            ('whether the payee is new equals null', 'counterparty.is_new', 'eq', None),
            ('the number of card payments on this card in the past 10 minutes is at least 100', 'f.card_count_10m', 'gte', 100),
            ('the memo is one of true, 1, and "A"', 'event.memo', 'in', [True, 1, 'A']),
            ('the date the customer first paid this payee is missing or null', 'event.counterparty.first_seen', 'is_missing', None),
            ('the transfer rail is one of RTGS, INTERNAL, and BEFTN', 'event.rail', 'in', ['RTGS','INTERNAL','BEFTN']),
            ('the memo contains any of these, ignoring case: ""', 'event.memo', 'contains_any', ['']),
            ('the amount is something other than the string " 500 "', 'event.amount', 'neq', ' 500 '),
            ('it is sent by RTGS', 'event.rail', 'eq', 'RTGS'),
            ('the customer is aged 60 or more', 'event.customer.age_band', 'eq', '60+'),
        ]
        for phrase, *leaf in cases:
            with self.subTest(phrase=phrase):
                self.assertEqual(compile_clause(phrase), ('leaf', *leaf))

    def test_group_truth_tables(self):
        a,b,c,d = 'the amount equals 1','the memo equals "B"','the rail equals RTGS','the merchant country equals "BD"'
        cases = [
            (f'both {a} and all of an empty list of conditions are met, which is always true', lambda a,b,c,d: a),
            (f'either {a} or any of an empty list of conditions are met, which is never true', lambda a,b,c,d: a),
            (f'all of these: {a}, it is not the case that either {b} or {c}, and {d}',lambda a,b,c,d:a and not (b or c) and d),
            (f'either both {a} and {b} or it is not the case that either {c} or {d}',lambda a,b,c,d:(a and b) or not(c or d)),
            (f'both either {a} or both {b} and {c} and {d}',lambda a,b,c,d:(a or (b and c)) and d),
            (f'both (either {a} or {b}) and (it is not the case that both {c} and {d})',lambda a,b,c,d:(a or b) and not(c and d)),
        ]
        for text, oracle in cases:
            with self.subTest(text=text):
                node = compile_clause(text)
                for flags in product([False,True], repeat=4):
                    a,b,c,d=flags
                    facts={'event.amount':int(a),'event.memo':'B' if b else '', 'event.rail':'RTGS' if c else '', 'event.merchant.country':'BD' if d else ''}
                    self.assertEqual(evaluate(node, facts), oracle(*flags), (node,flags))
