"""Event-time history, built-in facts and the official feature catalog."""

from collections import defaultdict
from datetime import date

OUT = ('TRANSFER', 'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY')
IN = ('SALARY_CREDIT', 'REMITTANCE_IN')
TRANSFER = ('TRANSFER',)
CARD = ('CARD_TXN',)
CASH = ('MFS_CASHOUT',)
LOGIN = ('LOGIN',)
ACCOUNT = 'account_id'
CUSTOMER = 'customer.id'
DEVICE = 'device_id'
CARD_ID = 'card_id'
PAYEE = 'counterparty.account_id'

EVENT_FIELDS = frozenset('''
type amount account_id customer.id customer.segment customer.age_band
customer.account_age_days customer.last_active_days customer.avg_monthly_out
customer.home_geo geo device_id rail memo counterparty.account_id counterparty.bank
counterparty.name counterparty.first_seen agent_id card_id merchant.id merchant.category
merchant.country entry_mode biller_category source source_country success old_device_id
new_device_id method beneficiary.account_id beneficiary.bank beneficiary.name ref_seq verdict
'''.split())
BUILTINS = frozenset('''
account.balance txn.hour txn.geo_is_home txn.amount_pct_of_monthly_avg
counterparty.is_new counterparty.first_seen_days counterparty.confirmed_fraud
counterparty.mins_since_beneficiary_add
'''.split())


def get(event, path):
    for key in path.split('.'):
        if not isinstance(event, dict):
            return None
        event = event.get(key)
    return event


def failed(event):
    return event.get('success') is False


def successful(event):
    return event.get('success') is True


# key, event types, window, aggregation, value field, include current, filter
FEATURES = {
    'agents_90m': (ACCOUNT, CASH, 90, 'distinct', 'agent_id', True, None),
    'bills_20m': (ACCOUNT, ('BILL_PAY',), 20, 'count', None, False, None),
    'card_30m': (CARD_ID, CARD, 30, 'count', None, False, None),
    'card_cnt_5m': (CARD_ID, CARD, 5, 'count', None, False, None),
    'card_count_10m': (CARD_ID, CARD, 10, 'count', None, False, None),
    'card_max_120m': (CARD_ID, CARD, 120, 'max', 'amount', True, None),
    'card_max_30m': (CARD_ID, CARD, 30, 'max', 'amount', False, None),
    'card_txn_15m': (CARD_ID, CARD, 15, 'count', None, False, None),
    'cash_count_60m': (CUSTOMER, CASH, 60, 'count', None, False, None),
    'cash_max_45m': (ACCOUNT, CASH, 45, 'max', 'amount', False, None),
    'cashouts_10m': (ACCOUNT, CASH, 10, 'count', None, False, None),
    'cp_senders_30m': (PAYEE, TRANSFER, 30, 'distinct', ACCOUNT, True, None),
    'cust_amt_60m': (CUSTOMER, TRANSFER + LOGIN, 60, 'sum', 'amount', False, None),
    'dev_big_60m': (DEVICE, TRANSFER + CASH, 60, 'count', None, False,
                    lambda event: event['amount'] >= 10000),
    'dev_fail_30m': (DEVICE, LOGIN, 30, 'count', None, False, failed),
    'dev_people_60m': (DEVICE, LOGIN + TRANSFER, 60, 'distinct', CUSTOMER, False, None),
    'devices_60m': (CUSTOMER, LOGIN, 60, 'distinct', DEVICE, False, None),
    'failed_25m': (CUSTOMER, LOGIN, 25, 'count', None, False, failed),
    'last_memo': (ACCOUNT, TRANSFER, None, 'last', 'memo', False, None),
    'last_out_memo': (ACCOUNT, TRANSFER + CASH, None, 'last', 'memo', False, None),
    'last_reset_method': (CUSTOMER, ('PASSWORD_RESET',), None, 'last', 'method', False, None),
    'mins_since_device_change': (CUSTOMER, ('DEVICE_CHANGE',), None, 'since', None, False, None),
    'mins_since_fail': (CUSTOMER, LOGIN, None, 'since', None, False, failed),
    'mins_since_login': (CUSTOMER, LOGIN, None, 'since', None, False, successful),
    'mins_since_out': (ACCOUNT, OUT, None, 'since', None, False, None),
    'mins_since_reset': (CUSTOMER, ('PASSWORD_RESET',), None, 'since', None, False, None),
    'mins_since_sim_swap': (CUSTOMER, ('SIM_SWAP',), None, 'since', None, False, None),
    'new_device': (CUSTOMER, ('DEVICE_CHANGE',), None, 'last', 'new_device_id', False, None),
    'out_cnt_60m': (ACCOUNT, OUT, 60, 'count', None, False, None),
    'out_new_sum_90m': (ACCOUNT, TRANSFER, 90, 'sum', 'amount', False,
                       lambda event: get(event, 'counterparty.first_seen') is None),
    'out_sum_30m_inc': (ACCOUNT, OUT, 30, 'sum', 'amount', True, None),
    'payers_60m': (PAYEE, TRANSFER, 60, 'distinct', ACCOUNT, False, None),
    'senders_15m': (PAYEE, TRANSFER, 15, 'distinct', ACCOUNT, True, None),
    'senders_to_cp_60m': (PAYEE, TRANSFER, 60, 'distinct', ACCOUNT, True, None),
    'small_card_10m': (CARD_ID, CARD, 10, 'count', None, False,
                       lambda event: event['amount'] <= 100),
    'tr_max_60m': (ACCOUNT, TRANSFER, 60, 'max', 'amount', False, None),
}
for minutes in (20, 30, 45, 60):
    FEATURES[f'failed_logins_{minutes}m'] = (CUSTOMER, LOGIN, minutes, 'count', None, False, failed)
for minutes in (10, 15, 20, 25, 30):
    FEATURES[f'out_count_{minutes}m'] = (ACCOUNT, OUT, minutes, 'count', None, False, None)
for minutes in (15, 30, 60, 90):
    FEATURES[f'out_sum_{minutes}m'] = (ACCOUNT, OUT, minutes, 'sum', 'amount', False, None)

KEYS = {definition[0] for definition in FEATURES.values()}
KNOWN = BUILTINS | {f'f.{name}' for name in FEATURES} | {f'event.{name}' for name in EVENT_FIELDS}


class History:
    def __init__(self):
        self.index = defaultdict(list)
        self.beneficiaries = {}

    def add(self, event, ts):
        for key in KEYS:
            value = get(event, key)
            if value is not None:
                self.index[key, value].append((ts, event))
        if event['type'] == 'BENEFICIARY_ADD':
            self.beneficiaries[get(event, CUSTOMER), get(event, 'beneficiary.account_id')] = ts

    def feature(self, name, event, ts):
        key, kinds, window, operation, field, include_current, predicate = FEATURES[name]
        key_value = get(event, key)
        if key_value is None:
            return None
        entries = self.index.get((key, key_value), ())
        candidates = []
        if include_current and event['type'] in kinds and (predicate is None or predicate(event)):
            candidates.append((ts, event))
        for earlier_ts, earlier in reversed(entries):
            if window is not None and (ts - earlier_ts).total_seconds() > window * 60:
                break
            if earlier['type'] not in kinds or (predicate and not predicate(earlier)):
                continue
            if operation == 'since':
                return int((ts - earlier_ts).total_seconds() // 60)
            if operation == 'last':
                return get(earlier, field)
            candidates.append((earlier_ts, earlier))
        if operation == 'count':
            return len(candidates)
        values = [get(item, field) for _, item in candidates] if field else []
        present = [value for value in values if value is not None]
        if operation == 'distinct':
            return len({(type(value), value) for value in present})
        if operation == 'sum':
            return sum(present)
        if operation == 'max':
            return max(present, default=None)
        return None

    def read(self, keyword, event, ts, balance, fraud):
        if keyword not in KNOWN:
            return None
        if keyword.startswith('event.'):
            return get(event, keyword[6:])
        if keyword.startswith('f.'):
            return self.feature(keyword[2:], event, ts)
        if keyword == 'account.balance':
            return balance
        if keyword == 'txn.hour':
            return ts.hour
        if keyword == 'txn.geo_is_home':
            return event['geo'] == event['customer']['home_geo'] if 'geo' in event else None
        if keyword == 'txn.amount_pct_of_monthly_avg':
            return event['amount'] * 100 // max(1, event['customer']['avg_monthly_out'])
        if event['type'] != 'TRANSFER':
            return None
        payee = event['counterparty']['account_id']
        first = event['counterparty']['first_seen']
        if keyword == 'counterparty.is_new':
            return first is None
        if keyword == 'counterparty.first_seen_days':
            return (ts.date() - date.fromisoformat(first)).days if first else None
        if keyword == 'counterparty.confirmed_fraud':
            return payee in fraud
        added = self.beneficiaries.get((get(event, CUSTOMER), payee))
        return int((ts - added).total_seconds() // 60) if added is not None else None
