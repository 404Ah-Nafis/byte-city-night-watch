"""Validate event envelopes, money fields and typed event-specific payloads."""

import re
from datetime import date, datetime

from facts import IN, OUT


class Reject(ValueError):
    pass


def required(event, name, kind, *, nullable=False):
    if name not in event or (event[name] is None and not nullable):
        raise Reject('MISSING_FIELD')
    value = event[name]
    if value is None:
        return None
    if type(value) is not kind:
        raise Reject('INVALID_FIELD')
    return value


def one_of(value, options):
    if value not in options:
        raise Reject('INVALID_FIELD')
    return value


def minimum(value, limit):
    if value < limit:
        raise Reject('INVALID_FIELD')
    return value


def timestamp(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+06:00', value):
        raise Reject('INVALID_FIELD')
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise Reject('INVALID_FIELD') from error


def day(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        raise Reject('INVALID_FIELD')
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise Reject('INVALID_FIELD') from error


TYPES = {
    'ANALYST_VERDICT': {'ref_seq': int, 'verdict': str},
    'BENEFICIARY_ADD': {'customer': dict, 'beneficiary': dict},
    'BILL_PAY': {'customer': dict, 'account_id': str, 'amount': int, 'biller_category': str},
    'CARD_TXN': {'customer': dict, 'account_id': str, 'amount': int, 'card_id': str,
                 'merchant': dict, 'entry_mode': str},
    'DEVICE_CHANGE': {'customer': dict, 'old_device_id': str, 'new_device_id': str},
    'LOGIN': {'customer': dict, 'device_id': str, 'geo': str, 'success': bool},
    'MFS_CASHOUT': {'customer': dict, 'account_id': str, 'amount': int, 'agent_id': str, 'geo': str},
    'PASSWORD_RESET': {'customer': dict, 'device_id': str, 'method': str},
    'REMITTANCE_IN': {'customer': dict, 'account_id': str, 'amount': int, 'source_country': str},
    'RULES_UPDATE': {'rules': dict},
    'SALARY_CREDIT': {'customer': dict, 'account_id': str, 'amount': int, 'source': str},
    'SESSION_END': {},
    'SESSION_START': {'config': dict},
    'SIM_SWAP': {'customer': dict},
    'TRANSFER': {'customer': dict, 'account_id': str, 'amount': int, 'rail': str,
                 'device_id': str, 'geo': str, 'counterparty': dict},
}
CUSTOMER = {'id': str, 'segment': str, 'age_band': str, 'account_age_days': int,
            'last_active_days': int, 'avg_monthly_out': int, 'home_geo': str}
PARTY = {'account_id': str, 'bank': str, 'name': str}
MERCHANT = {'id': str, 'category': str, 'country': str}
ACCOUNT = {'account_id': str, 'customer_id': str, 'balance': int}


def fields(block, schema):
    return {name: required(block, name, kind) for name, kind in schema.items()}


def rules(block):
    result = fields(block, {'version': str, 'default': dict, 'rules': list})
    result['default'] = fields(result['default'], {'decision': str, 'reason': str})
    result['rules'] = [fields(rule, {'id': str, 'priority': int, 'enabled': bool, 'text': str})
                       if isinstance(rule, dict) else invalid() for rule in result['rules']]
    return result


def invalid():
    raise Reject('INVALID_FIELD')


def validate(raw):
    event = fields(raw, {'session_id': str, 'seq': int, 'type': str, 'ts': str, 'received_at': str})
    kind = event['type']
    if kind not in TYPES:
        raise Reject('UNKNOWN_TYPE')
    minimum(event['seq'], 1)
    if not event['session_id'] or (event['seq'] == 1) != (kind == 'SESSION_START'):
        invalid()
    ts = timestamp(event['ts'])
    if timestamp(event['received_at']) < ts:
        invalid()
    event.update(fields(raw, TYPES[kind]))
    if 'customer' in event:
        customer = fields(event['customer'], CUSTOMER)
        one_of(customer['segment'], ('STUDENT', 'SALARIED', 'BUSINESS', 'ELDERLY', 'EXPAT_FAMILY', 'GENERAL'))
        one_of(customer['age_band'], ('18-25', '26-35', '36-45', '46-59', '60+'))
        for name in ('account_age_days', 'last_active_days', 'avg_monthly_out'):
            minimum(customer[name], 0)
        event['customer'] = customer
    if kind in OUT + IN:
        minimum(event['amount'], 1)
    # These two cross-type inputs are explicitly named by feature definitions.
    # They are optional on these types; unrelated extra fields stay outside state.
    if kind == 'MFS_CASHOUT' and type(raw.get('device_id')) is str:
        event['device_id'] = raw['device_id']
    if kind == 'LOGIN' and type(raw.get('amount')) is int:
        event['amount'] = raw['amount']
    if kind in ('TRANSFER', 'MFS_CASHOUT') and 'memo' in raw:
        event['memo'] = required(raw, 'memo', str, nullable=True)
    if kind == 'TRANSFER':
        party = fields(event['counterparty'], PARTY)
        party['first_seen'] = required(event['counterparty'], 'first_seen', str, nullable=True)
        if party['first_seen'] is not None:
            day(party['first_seen'])
        event['counterparty'] = party
        one_of(event['rail'], ('NPSB', 'BEFTN', 'RTGS', 'INTERNAL'))
    elif kind == 'CARD_TXN':
        event['merchant'] = fields(event['merchant'], MERCHANT)
        one_of(event['entry_mode'], ('ONLINE', 'POS'))
    elif kind == 'BENEFICIARY_ADD':
        event['beneficiary'] = fields(event['beneficiary'], PARTY)
    elif kind == 'ANALYST_VERDICT':
        minimum(event['ref_seq'], 1)
        one_of(event['verdict'], ('FRAUD', 'LEGIT'))
    elif kind == 'RULES_UPDATE':
        event['rules'] = rules(event['rules'])
    elif kind == 'SESSION_START':
        config = fields(event['config'], {'night_start': str, 'night_end': str, 'hold_capacity_per_hour': int,
                                         'gap_timeout_ms': int, 'accounts': list, 'rules': dict})
        if timestamp(config['night_end']) < timestamp(config['night_start']):
            invalid()
        minimum(config['hold_capacity_per_hour'], 0)
        minimum(config['gap_timeout_ms'], 0)
        config['accounts'] = [fields(account, ACCOUNT) if isinstance(account, dict) else invalid()
                              for account in config['accounts']]
        for account in config['accounts']:
            minimum(account['balance'], 0)
        for key in ('account_id', 'customer_id'):
            if len({account[key] for account in config['accounts']}) != len(config['accounts']):
                invalid()
        config['rules'] = rules(config['rules'])
        event['config'] = config
    return event, ts
