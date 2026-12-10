"""Compile locally first and optionally translate unresolved rules under a deadline."""

import asyncio
import json
import logging
import os
from urllib.request import Request, urlopen

from facts import EVENT_FIELDS, FEATURES, KNOWN
from rules import CompilationError, assemble, compile_text, keywords, outcome_parts, protect_strings

LOGGER = logging.getLogger('night_watch')

OPERATORS = {'eq', 'neq', 'gt', 'gte', 'lt', 'lte', 'in', 'not_in', 'contains_any', 'is_missing'}
FILTERS = {
    'dev_big_60m': 'amount >= 10000', 'dev_fail_30m': 'success == false',
    'failed_25m': 'success == false', 'mins_since_fail': 'success == false',
    'mins_since_login': 'success == true', 'out_new_sum_90m': 'counterparty.first_seen is missing',
    'small_card_10m': 'amount <= 100',
}

SYSTEM = """Translate the synthetic Night Watch contest rule texts into exact ASTs.
Return a JSON object {"rules":[{"when": CONDITION,"decision":"HOLD","reason":"NONE","freeze":false,"stop":false}]} containing one entry per input text in order.
A CONDITION is {"fact":"event.amount","op":"gte","value":500}, {"all":[...]}, {"any":[...]}, or {"not":CONDITION}.
Operators are eq, neq, gt, gte, lt, lte, in, not_in, contains_any, is_missing. Only strict comparisons. Preserve quoted strings, Unicode, order, number and boolean types, grouping and negation. 'Was swapped 60 minutes ago or less' is lte 60 on minutes since SIM swap. One of / none of always takes an array. 'Do not check any further rules' sets stop true; 'keep checking the rest' sets stop false. Freeze is false unless explicitly stated. Match each fact to the catalog. An undefined window or unknown fact must use an unknown.* key. Do not add any implied checks. In this language transfer to a never-paid payee expresses counterparty.is_new, with no extra event.type check because the fact is absent for non-transfers.
Decisions: APPROVE, HOLD, DECLINE. Reasons: ACCOUNT_TAKEOVER, MULE_ACTIVITY, SOCIAL_ENGINEERING_SCAM, CARD_TESTING, DORMANT_REACTIVATION, NONE.
Enums: rails NPSB, BEFTN, RTGS, INTERNAL. Segments STUDENT, SALARIED, BUSINESS, ELDERLY, EXPAT_FAMILY, GENERAL. Age bands 18-25, 26-35, 36-45, 46-59, 60+. Entry modes ONLINE, POS.
"""

CATALOG = {
    'event_fields': sorted('event.' + key for key in EVENT_FIELDS),
    'builtins': {
        'account.balance': 'available balance just before the money-out event',
        'txn.hour': 'Dhaka hour when the payment happened',
        'txn.geo_is_home': 'where the event happened equals the customer home geography',
        'txn.amount_pct_of_monthly_avg': 'floor(amount * 100 / max(1, customer average monthly outgoing amount))',
        'counterparty.is_new': 'the transfer payee has never previously been paid by this customer',
        'counterparty.first_seen_days': 'local calendar days since first payment to the transfer payee',
        'counterparty.confirmed_fraud': 'earlier analyst FRAUD verdict on any transfer to this payee',
        'counterparty.mins_since_beneficiary_add': 'full minutes since current customer added this transfer payee as a beneficiary',
    },
    'feature_columns': ['key', 'event_types', 'minutes', 'aggregation', 'value_field', 'includes_current', 'filter'],
    'features': {
        'f.' + name: [*definition[:-1], FILTERS.get(name, 'success == false' if name.startswith('failed_logins_') else None)]
        for name, definition in FEATURES.items()
    },
}


def to_condition(node, depth=0):
    if not isinstance(node, dict) or depth > 8:
        raise CompilationError('Invalid model AST')
    for key in ('all', 'any', 'not'):
        if set(node) == {key}:
            if key == 'not':
                return (key, to_condition(node[key], depth + 1))
            if isinstance(node[key], list):
                return (key, tuple(to_condition(child, depth + 1) for child in node[key]))
            raise CompilationError('Invalid condition group')
    if set(node) != {'fact', 'op', 'value'}:
        raise CompilationError('Invalid comparison fields')
    keyword, operation, value = node['fact'], node['op'], node['value']
    if not isinstance(keyword, str) or operation not in OPERATORS:
        raise CompilationError('Unknown model AST operator')
    if operation in ('in', 'not_in', 'contains_any'):
        if not isinstance(value, list):
            raise CompilationError('Expected a list')
        if operation == 'contains_any' and any(not isinstance(item, str) for item in value):
            raise CompilationError('Expected a string list')
    if operation in ('gt', 'gte', 'lt', 'lte') and type(value) is not int:
        raise CompilationError('Integer comparison requires an integer threshold')
    if operation in ('eq', 'neq') and type(value) not in (int, bool, str, type(None)):
        raise CompilationError('Invalid equality operand')
    if keyword not in KNOWN:
        keyword = 'unknown.fact'
    return ('leaf', keyword, operation, value)


def translate(texts, model, key, base):
    params = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': SYSTEM + json.dumps(CATALOG)},
            {'role': 'user', 'content': json.dumps(texts, ensure_ascii=False)},
        ],
        'response_format': {'type': 'json_object'},
    }
    request = Request(base.rstrip('/') + '/chat/completions', data=json.dumps(params).encode(),
                      headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
    with urlopen(request, timeout=1.0) as res:
        parsed = json.load(res)
    entries = json.loads(parsed['choices'][0]['message']['content'])['rules']
    if not isinstance(entries, list) or len(entries) != len(texts):
        raise CompilationError('Wrong number of translated rules')
    compiled = {}
    for text, entry in zip(texts, entries):
        masked, _ = protect_strings(text)
        _, outcome, reason, freeze, stop = outcome_parts(masked)
        compiled[text] = (to_condition(entry['when']), outcome, reason, freeze, stop)
    return compiled


async def compile_ruleset(ruleset):
    model = os.getenv('NIGHT_WATCH_MODEL')
    key = os.getenv('OPENAI_API_KEY')
    if not (model and key):
        return assemble(ruleset)

    # Retain deterministic local translations. Only unresolved texts leave the process.
    compiled = {}
    unresolved = []
    for text in dict.fromkeys(rule['text'] for rule in ruleset['rules'] if rule['enabled']):
        try:
            compiled[text] = compile_text(text)
            if all(name in KNOWN or name in ('unknown.risk_score', 'unknown.feature')
                   for name in keywords(compiled[text][0])):
                continue
        except CompilationError:
            pass
        unresolved.append(text)
    if unresolved:
        try:
            base = os.getenv('NIGHT_WATCH_MODEL_BASE', 'https://api.openai.com/v1')
            translated = await asyncio.wait_for(
                asyncio.to_thread(translate, unresolved, model, key, base), timeout=1.25
            )
            compiled.update(translated)
        except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError) as exc:
            LOGGER.warning('Optional translation unavailable (%s)', type(exc).__name__)
    if any(text not in compiled for text in unresolved):
        raise CompilationError('Unresolved English condition')
    return assemble(ruleset, compiled.__getitem__)
