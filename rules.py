"""Compile spoken conditions and evaluate typed rule trees in priority order."""

import ast
import json
import operator
import re
import unicodedata
from dataclasses import dataclass

from facts import FEATURES

SEVERITY = {'APPROVE': 0, 'HOLD': 1, 'DECLINE': 2}
REASONS = {
    'account takeover': 'ACCOUNT_TAKEOVER', 'mule activity': 'MULE_ACTIVITY',
    'social engineering scam': 'SOCIAL_ENGINEERING_SCAM', 'card testing': 'CARD_TESTING',
    'dormant reactivation': 'DORMANT_REACTIVATION', 'no fraud reason': 'NONE',
}
EVENT_TYPES = {
    r'\btransfers?\b': 'TRANSFER', r'\bmfs cash[- ]?out\b': 'MFS_CASHOUT',
    r'\bcard (?:payment|transaction)\b': 'CARD_TXN', r'\bbill payment\b': 'BILL_PAY',
    r'\bsalary credit\b': 'SALARY_CREDIT', r'\bincoming remittance\b': 'REMITTANCE_IN',
    r'\bbeneficiary add\b': 'BENEFICIARY_ADD', r'\bpassword reset\b': 'PASSWORD_RESET',
    r'\bdevice change\b': 'DEVICE_CHANGE', r'\bsim swap\b': 'SIM_SWAP',
    r'\blogin\b': 'LOGIN', r'\banalyst verdict\b': 'ANALYST_VERDICT',
}
ENUMS = {
    'event.rail': {'npsb': 'NPSB', 'beftn': 'BEFTN', 'rtgs': 'RTGS', 'internal': 'INTERNAL',
                   'within the bank': 'INTERNAL', 'same bank': 'INTERNAL'},
    'event.customer.segment': {
        'student': 'STUDENT', 'salaried': 'SALARIED', 'business': 'BUSINESS',
        'elderly': 'ELDERLY', 'expat family': 'EXPAT_FAMILY', 'general': 'GENERAL',
    },
    'event.customer.age_band': {'18 to 25':'18-25','26 to 35':'26-35','36 to 45':'36-45','46 to 59':'46-59','18-25':'18-25', '26-35':'26-35', '36-45':'36-45', '46-59':'46-59', '60 or more': '60+', '60 or older': '60+', r'60\+': '60+'},
    'event.entry_mode': {'online': 'ONLINE', 'pos': 'POS', 'at a point of sale':'POS', 'point of sale': 'POS'},
    'event.verdict': {'fraud': 'FRAUD', 'legit': 'LEGIT'},
}
ALIAS = (
    (r'available balance|account balance|balance (?:before|of)|could still spend|spendable balance', 'account.balance'),
    (r'hour (?:in|on|of|when|shown)|dhaka (?:hour|clock)|\bhour\b', 'txn.hour'),
    (r'percent(?:age)? of|% of', 'txn.amount_pct_of_monthly_avg'),
    (r'home (?:city|district|location|geo)|usual (?:city|district|location)|geo is home', 'txn.geo_is_home'),
    (r'confirmed (?:as )?(?:a )?fraud|analysts? (?:have )?(?:confirmed|marked)|known (?:fraudster|fraud)', 'counterparty.confirmed_fraud'),
    (r'(?:days? (?:since|ago)|how long ago).*?(?:first paid|first seen)|(?:first paid|first seen).*?days?', 'counterparty.first_seen_days'),
    (r'first (?:paid|seen)(?: date| on)|date.*first paid', 'event.counterparty.first_seen'),
    (r'beneficiary.*minutes?|(?:last )?added.*beneficiary.*(?:ago|minutes?)', 'counterparty.mins_since_beneficiary_add'),
    (r'never paid|first[- ]time payee|new payee|payee is new|new counterparty|payee.*(?:not|no) paid', 'counterparty.is_new'),
    (r'last.*reset method|method.*(?:last|latest|most recent).*reset|(?:last|latest|most recent).*password.*method|password.*reset.*method', 'f.last_reset_method'),
    (r'(?:last|latest|most recent|previous|earlier).*memo|memo.*(?:last|latest|most recent|previous|earlier)', 'f.last_memo'),
    (r'\bmemo\b|payment note|customer note|message (?:on|attached)', 'event.memo'),
    (r'account (?:age|was opened)|days? (?:old|since .*account.*open)|(?:how old|age of) .*account', 'event.customer.account_age_days'),
    (r'last active|days? (?:of )?inactiv|days? since .*active|inactive for|dormant for', 'event.customer.last_active_days'),
    (r'monthly (?:average|outgoing)|average monthly', 'event.customer.avg_monthly_out'),
    (r'\bsegment\b|\belderly customers?\b|\b(?:student|salaried|business|general) customers?\b|expat famil', 'event.customer.segment'),
    (r'age band|\baged?\b', 'event.customer.age_band'),
    (r'remittance.*(?:source )?country|source country', 'event.source_country'),
    (r'merchant.*country|country.*merchant', 'event.merchant.country'),
    (r'merchant.*categor|categor.*merchant', 'event.merchant.category'),
    (r'merchant.*(?:identifier| id)|merchant is', 'event.merchant.id'),
    (r'biller.*categor|categor.*biller', 'event.biller_category'),
    (r'payee.*(?:identifier|account number|account id)|counterparty account', 'event.counterparty.account_id'),
    (r'payee.*bank|counterparty bank', 'event.counterparty.bank'),
    (r'payee.*name|counterparty name', 'event.counterparty.name'),
    (r'beneficiary.*bank', 'event.beneficiary.bank'),
    (r'beneficiary.*name', 'event.beneficiary.name'),
    (r'beneficiary.*account', 'event.beneficiary.account_id'),
    (r'entry mode|point of sale|\bonline\b|\bpos\b', 'event.entry_mode'),
    (r'\brail\b|\bnpsb\b|\bbeftn\b|\brtgs\b|\binternal\b|within the bank', 'event.rail'),
    (r'old device', 'event.old_device_id'),
    (r'new device', 'event.new_device_id'),
    (r'\bdevice\b', 'event.device_id'),
    (r'transaction location|event location|\bgeo\b|\blocation\b|\bcity\b|sent from|made in', 'event.geo'),
    (r'agent.*(?:identifier| id)|\bagent\b', 'event.agent_id'),
    (r'card.*(?:identifier| id)', 'event.card_id'),
    (r'customer.*(?:identifier| id)', 'event.customer.id'),
    (r'account.*(?:identifier| id)', 'event.account_id'),
    (r'salary (?:source|payer)|who paid the salary', 'event.source'),
    (r'reset method|how.*reset', 'event.method'),
    (r'\bverdict\b', 'event.verdict'),
    (r'\b(?:succeeded|successful|success)\b', 'event.success'),
    (r'\bamount\b|\btaka\b|\bvalue of (?:this|the) (?:payment|transfer)\b', 'event.amount'),
)
SPECIFIC_FIELDS = (
    (r'(?:method|means).*this (?:password )?reset|this password reset.*method|how (?:this|the) password was reset', 'event.method'),
    (r'(?:device|handset).*(?:before|prior to) the change|previous handset', 'event.old_device_id'),
    (r'(?:device|handset).*after the change|replacement handset', 'event.new_device_id'),
    (r'age.*(?:account opened|account opening)|days? since.*(?:opened|opening).*account', 'event.customer.account_age_days'),
    (r"(?:own|source|sender.s|customer.s) account (?:number|identifier|id)|account used for this payment", 'event.account_id'),
    (r'(?:payee|recipient).*account (?:number|identifier|id)|account (?:number |identifier |id )?(?:of|for) (?:the |this )?(?:payee|recipient)', 'event.counterparty.account_id'),
    (r'bank (?:of|for) (?:the |this )?(?:payee|recipient)|recipient.s bank', 'event.counterparty.bank'),
    (r'name (?:of|for) (?:the |this )?(?:payee|recipient)|recipient.s name', 'event.counterparty.name'),
    (r'name of (?:the )?(?:saved |new )?(?:beneficiary|saved payee)', 'event.beneficiary.name'),
    (r'bank of (?:the )?(?:saved |new )?(?:beneficiary|saved payee)', 'event.beneficiary.bank'),
    (r'account (?:saved|added) as|account .* (?:saved|added) (?:as a )?beneficiary', 'event.beneficiary.account_id'),
    (r'(?:identifier|number|id) of (?:the |this )?card|which card', 'event.card_id'),
    (r'(?:identifier|number|id) of (?:the |this )?merchant', 'event.merchant.id'),
    (r'(?:goods|what).*merchant sells|merchant sells|kind of merchant', 'event.merchant.category'),
    (r'how (?:the|this) card was used|way .*card was used', 'event.entry_mode'),
    (r'kind of bill|type of bill|bill category', 'event.biller_category'),
    (r'(?:employer|who paid).*salary|salary.*employer', 'event.source'),
    (r'country.*(?:remittance|remitted)|remittance came from', 'event.source_country'),
    (r'whether .*login (?:worked|succeeded|was successful)', 'event.success'),
    (r'text (?:written|attached|entered)|(?:customer|they) wrote|payment message', 'event.memo'),
    (r'(?:district|city|place) where (?:the |this )?(?:payment|transfer|event|transaction)', 'event.geo'),
    (r'available (?:in|to spend)|still (?:spend|available)|balance|remaining funds|spending power', 'account.balance'),
    (r'percent|as a share of', 'txn.amount_pct_of_monthly_avg'),
    (r'(?:whether|happened|made|matches|matches?|same as|differs|took place|from (?:their|the customer.s)|at home|exactly).*(?:home|usual)|(?:home|usual) (?:city|district|location).*(?:matches|same as|where)', 'txn.geo_is_home'),
    (r'(?:home|usual) (?:city|district|location|geo)|where the customer (?:usually|normally)', 'event.customer.home_geo'),
    (r'(?:confirmed|identified|marked|labelled|labeled|flagged|declared|known).*fraud|fraudster.*(?:confirmed|analyst)', 'counterparty.confirmed_fraud'),
    (r'days?.*(?:first (?:paid|payment|transfer)|initial payment)|first (?:payment|transfer).*days?', 'counterparty.first_seen_days'),
    (r'(?:payee|recipient).*first time|first time.*(?:payee|recipient)|new (?:to|recipient)|has not paid|hasn.t paid', 'counterparty.is_new'),
    (r'date.*first (?:paid|payment)|first payment date', 'event.counterparty.first_seen'),
    (r'(?:reference|sequence|number).*verdict|referenced (?:sequence|event)|sequence.*earlier event', 'event.ref_seq'),
)
OPERATORS = (
    (r'is missing or null|(?:is|was) (?:missing|null)|has no value', 'is_missing'),
    (r'contains any (?:one )?of', 'contains_any'),
    (r'(?:is |are )?none of', 'not_in'),
    (r'(?:is |are )?one of', 'in'),
    (r'is not equal to|does not equal|is something other than', 'neq'),
    (r'no more than|at most', 'lte'),
    (r'at least', 'gte'),
    (r'more than|greater than', 'gt'),
    (r'less than|fewer than', 'lt'),
    (r'is equal to|equals|exactly|equal to', 'eq'),
)


class CompilationError(ValueError):
    pass


def normalize(value):
    return unicodedata.normalize('NFC', value).lower()


def equal(left, right):
    return type(left) is type(right) and left == right


NUMERIC = {'gt': operator.gt, 'gte': operator.ge, 'lt': operator.lt, 'lte': operator.le}


def evaluate(condition, facts):
    if condition[0] == 'all':
        return all(evaluate(child, facts) for child in condition[1])
    if condition[0] == 'any':
        return any(evaluate(child, facts) for child in condition[1])
    if condition[0] == 'not':
        return not evaluate(condition[1], facts)
    _, keyword, comparison, expected = condition
    actual = facts[keyword]
    if comparison == 'is_missing':
        return actual is None
    if actual is None:
        return False
    if comparison in NUMERIC:
        return type(actual) is int and type(expected) is int and NUMERIC[comparison](actual, expected)
    if comparison in ('eq', 'neq'):
        return type(actual) is type(expected) and (equal(actual, expected) == (comparison == 'eq'))
    if comparison in ('in', 'not_in'):
        found = any(equal(actual, item) for item in expected)
        return found == (comparison == 'in')
    if comparison == 'contains_any' and isinstance(actual, str):
        normalized = normalize(actual)
        return any(normalize(item) in normalized for item in expected)
    return False


def keywords(condition):
    if condition[0] == 'leaf':
        yield condition[1]
    elif condition[0] == 'not':
        yield from keywords(condition[1])
    else:
        for child in condition[1]:
            yield from keywords(child)


def feature(phrase):
    """Resolve named history by measurement, event family, partition, filter and window."""
    has = lambda pattern: re.search(pattern, phrase) is not None
    card = has(r'card (?:payment|transaction|charge)|(?:this|same|that) card|on the card')
    cash = has(r'cash[- ]?out|cashed out|cash(?: withdrawals?)?.*through mfs|mfs withdrawals?')
    transfers = has(r'\btransfer(?:s|red|ring)?\b')
    bills = has(r'bill payments?|payments? of bills|bills? paid|paid .*bills?')
    out = has(r'outgoing (?:payments?|transactions?|amount)|money[- ]out') or (card and cash and transfers and bills)
    logins = has(r'log(?:ged|ging)?[ -]?(?:in|on)|sign(?:ed|ing)?[ -]?in')
    failed = has(r'fail|unsuccessful|success.*false|did not succeed')
    if has(r'(?:minutes?|time) (?:ago|since|elapsed)|minutes? .{0,35}(?:passed|elapsed) since|since .{0,40}(?:last|latest|recent)|how long ago|minutes? or (?:less|more) ago'):
        for test, keyword in [
            (has(r'beneficiar|saved .*payee'), 'counterparty.mins_since_beneficiary_add'),
            (has(r'\bsim\b'), 'f.mins_since_sim_swap'),
            (has(r'device.*chang|chang.*device|switch.*device'), 'f.mins_since_device_change'),
            (has(r'reset|password'), 'f.mins_since_reset'),
            (logins and failed, 'f.mins_since_fail'), (logins, 'f.mins_since_login'),
            (out, 'f.mins_since_out'),
        ]:
            if test:
                return keyword

    recent = has(r'\b(?:latest|last|prior|previous|earlier|most recent)\b')
    if recent:
        if has(r'memo|note|message') and (transfers or cash or out):
            return 'f.last_out_memo' if cash or out else 'f.last_memo'
        if has(r'method|means|how') and has(r'password') and has(r'reset') and not logins:
            return 'f.last_reset_method'
        if has(r'new device|switched to|moved to|device (?:used|adopted|after)') and has(r'chang|switch'):
            return 'f.new_device'

    windows = re.findall(r'(?<![\w-])(\d+)\s*-?\s*minutes?\b', phrase)
    if not windows:
        return None
    scoped = re.search(r'(?:past|last|preceding|previous|prior|in|during|over|within)\s+(?:the\s+)?(\d+)\s*-?\s*minutes?', phrase)
    w = int(scoped[1] if scoped else windows[0])
    distinct = has(r'distinct|different|unique|separate')
    current = r'(?:the |this )?(?:current|present|this|it\b)|this (?:one|payment|transfer|event|cash-out)'
    incl = has(r'(?:including|counting) (?:the )?(?:transaction|payment|event) (?:at hand|being (?:assessed|evaluated))') or has(r'(?:includ(?:e|es|ing)|counting|counts?) (?:' + current + r')|also counts|(?:this|current|present) [\w-]+ (?:is |also )?(?:included|counted|counts)')
    if has(r'(?:not|without) (?:counting|including)|do(?:es)? not (?:count|include) (?:this|the current)'):
        incl = False
    device = has(r'(?:same|this|that|current|shared|the) device\b|device (?:used|shared) (?:here|by this)')
    maximum = has(r'largest|maximum|highest|biggest|greatest|most expensive|peak')
    total = has(r'\bsum\b|\btotal\b|combined|altogether|added together|in all')
    name = None
    if distinct and has(r'agent'):
        name = f'agents_{w}m'
    elif distinct and has(r'senders?|payers?|payee|recipients?|destination|sending accounts?|source accounts?'):
        name = {15:'senders_15m', 30:'cp_senders_30m', 60:'senders_to_cp_60m' if incl else 'payers_60m'}.get(w)
    elif device and distinct and has(r'customer|people|person|individual|user'):
        name = f'dev_people_{w}m'
    elif distinct and has(r'device') and logins:
        name = f'devices_{w}m'
    elif device and failed and logins:
        name = f'dev_fail_{w}m'
    elif device and transfers and cash and BIG_FILTER.search(phrase):
        name = f'dev_big_{w}m'
    elif failed and logins:
        name = 'failed_25m' if w == 25 else f'failed_logins_{w}m'
    elif out:
        if total:
            name = f'out_sum_{w}m' + ('_inc' if incl else '')
        elif not maximum:
            name = 'out_cnt_60m' if w == 60 else f'out_count_{w}m'
    elif card:
        if maximum:
            name = f'card_max_{w}m'
        elif SMALL_FILTER.search(phrase) and w == 10:
            name = 'small_card_10m'
        elif not total:
            name = {5:'card_cnt_5m', 10:'card_count_10m', 15:'card_txn_15m', 30:'card_30m'}.get(w)
    elif cash and not transfers:
        name = f'cash_max_{w}m' if maximum else ('cashouts_10m' if w == 10 else f'cash_count_{w}m')
    elif bills:
        name = f'bills_{w}m'
    elif transfers and logins and total:
        name = f'cust_amt_{w}m'
    elif transfers and maximum:
        name = f'tr_max_{w}m'
    elif transfers and total and has(r'new (?:payee|recipient)|never paid|(?:first.seen|first (?:paid|payment)|date .*paid).*(?:missing|null)'):
        name = f'out_new_sum_{w}m'

    if has(r'\b(?:mean|median|minimum|smallest|average)\b'):
        return 'unknown.feature'
    if name in FEATURES:
        # Explicit incompatible grouping or inclusion describes an undefined measurement.
        key, _, _, _, _, include_current, _ = FEATURES[name]
        if (incl and not include_current) or (include_current and has(r'excluding (?:this|the current)')):
            return 'unknown.feature'
        if cash and not out and not transfers and not distinct:
            if (key == 'customer.id' and has(r'(?:the same|this) account')) or (key == 'account_id' and has(r'(?:the same|this) customer')):
                return 'unknown.feature'
        return 'f.' + name
    if any((name, out, transfers, card, cash, bills, logins, maximum, total, distinct)):
        return 'unknown.feature'
    return None


# A feature's per-payment predicate must not consume the count threshold.
SMALL_FILTER = re.compile(r'(?:\b(?:of|for|worth|costing|amount(?:s)?(?: (?:is|was|were|are|of))?|each(?: of)?)\s+)(?:(?:no more than|at most) 100\b|100(?: taka)? or (?:less|fewer)\b)')
BIG_FILTER = re.compile(r'(?:at least 10000\b|10000(?: taka)? or more\b)')


def identify(phrase):
    found = feature(phrase)
    if found:
        return found
    if re.search(r'\b(?:event type|type of (?:event|payment|transaction)|kind of (?:event|payment|transaction))\b', phrase):
        return 'event.type'
    if re.search(r'risk score|risk rating|fraud score', phrase):
        return 'unknown.risk_score'
    for pattern, keyword in SPECIFIC_FIELDS + ALIAS:
        if re.search(pattern, phrase):
            if keyword == 'f.last_memo' and re.search(r'cash[- ]?out|outgoing', phrase):
                return 'f.last_out_memo'
            return keyword
    if re.search(r'\b(?:kind|type) of (?:event|payment|transaction)\b|event type|this is|it is|it\'s|this event', phrase):
        return 'event.type'
    if any(re.search(pattern, phrase) for pattern in EVENT_TYPES):
        return 'event.type'
    return 'unknown.fact'


def literals(text, quotes, enum):
    # Consume enum phrases, quoted strings and scalars in source order.
    enum_patterns = sorted((enum or {}).items(), key=lambda pair: -len(pair[0]))
    branches = [f'(?P<v{i}>(?<!\\w)(?:{pattern})(?!\\w))' for i, (pattern, _) in enumerate(enum_patterns)]
    branches += [r'(?P<quote>Q\d+Q)', r'(?P<number>(?<![\w-])-?\d+(?![\w+]|-\d))', r'\b(?P<word>true|false|null)\b']
    results = []
    for match in re.finditer('|'.join(branches), text, re.I):
        group = match.lastgroup
        if group.startswith('v'):
            results.append(enum_patterns[int(group[1:])][1])
        elif group == 'quote':
            results.append(quotes[int(match[0][1:-1])])
        elif group == 'number':
            results.append(int(match[0]))
        else:
            results.append({'true': True, 'false': False, 'null': None}[match[0].lower()])
    return results


def leaf(text, quotes):
    phrase = text.lower().strip(' ,:;.()')
    if re.fullmatch(r'(?:all|any)(?: one)? (?:of |in )?(?:an? |the )?empty (?:list|group)(?: of conditions)?.*', phrase):
        return ('any' if phrase.startswith('any') else 'all', ())
    if phrase in ('always', 'unconditionally'):
        return ('all', ())
    keyword = identify(phrase)
    enum = EVENT_TYPES if keyword == 'event.type' else ENUMS.get(keyword)
    comparand = phrase
    if keyword == 'f.dev_big_60m':
        comparand = BIG_FILTER.sub('', comparand, count=1)
    elif keyword == 'f.small_card_10m':
        comparand = SMALL_FILTER.sub('', comparand, count=1)
    elif keyword == 'f.out_new_sum_90m':
        comparand = re.sub(r'(?:first.seen|date.{0,65}?(?:first paid|first payment)|first payment date).{0,30}?(?:missing or null|missing|null)', ' ', comparand, count=1)
    elif keyword.startswith(('f.failed_', 'f.dev_fail_', 'f.mins_since_')):
        comparand = re.sub(r'(?:success|result|login outcome) (?:equals|is equal to|is|was) (?:true|false)', ' ', comparand, count=1)
    if keyword == 'txn.geo_is_home':
        # "Exactly the home city" describes the fact itself, before any outer comparison.
        comparand = re.sub(r'exactly (?=(?:the |their |this |customer|home|where))', '', comparand)
    # A comparison inside an undefined history measurement describes its filter.
    # A final missing test applies to that entire measurement.
    if keyword.startswith('unknown.') and re.search(r'is missing or null$', comparand):
        return ('leaf', keyword, 'is_missing', None)
    candidates = [(m.start(), m, op) for pattern, op in OPERATORS if (m := re.search(pattern, comparand))]
    if candidates:
        _, match, mode = min(candidates, key=lambda item: item[0])
        if mode == 'is_missing':
            return ('leaf', keyword, mode, None)
        after = comparand[match.end():]
        values = literals(after, quotes, enum)
        if mode in ('in', 'not_in', 'contains_any'):
            if re.search(r'empty (?:list|set|array)', after):
                values = []
            elif not values:
                raise CompilationError('List has no recognized members')
            if mode == 'contains_any' and any(type(item) is not str for item in values):
                raise CompilationError('Substring list requires strings')
            return ('leaf', keyword, mode, values)
        if not values:
            raise CompilationError(f'Missing value for {keyword}')
        return ('leaf', keyword, mode, values[0])

    if keyword == 'event.customer.age_band':
        values = literals(phrase, quotes, enum)
        if values:
            return ('leaf', keyword, 'eq', values[0])
    bound = re.search(r'(?<![\w-])(-?\d+)\s*(?:taka|minutes?|days?|times?|percent|%|years?)?\s*(?:ago\s+)?or\s+(more|less|fewer)', comparand)
    if bound:
        return ('leaf', keyword, 'gte' if bound[2] == 'more' else 'lte', int(bound[1]))
    # Remove the historical window before taking an implicit equality threshold.
    if keyword.startswith(('f.', 'unknown.')):
        comparand = re.sub(r'(?:last |past |previous |preceding )?\b\d+\s*-?\s*minutes?\b', ' ', comparand)
    values = literals(comparand, quotes, enum)
    if values:
        return ('leaf', keyword, 'eq', values[0])
    if keyword in ('counterparty.is_new', 'counterparty.confirmed_fraud', 'txn.geo_is_home', 'event.success'):
        negated = re.search(r"\b(?:not|outside|different|unsuccessful)\b", phrase)
        if keyword == 'counterparty.is_new' and re.search(r"(?:not|never|hasn't) paid", phrase):
            negated = False
        return ('leaf', keyword, 'eq', not bool(negated))
    raise CompilationError(f'Missing comparison in {text!r}')


# Mark conjunctions inside literal lists or descriptions before parsing logical groups.
MEMBER = (r'(?:(?:a|an)\s+)?(?:the (?:number|string|boolean)\s+)?(?:Q\d+Q|60\+|\d+ to \d+|\d+-\d+|-?\d+|true|false|null|'
          + '|'.join(p for table in [*ENUMS.values(), EVENT_TYPES] for p in table) + r')(?!\w)')
VALUE_LIST = re.compile(
    r'(?:one of|none of|contains any (?:one )?of)(?: (?:these|the following|these values|the values))*'
    r'(?:,? ignoring case)?\s*:?\s*' + MEMBER +
    r'(?:(?:\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+)' + MEMBER + r')*', re.I)
TYPE_PAIR = re.compile(r'\b(?:logins?|transfers?|logged in|mfs cash[- ]?outs?|card payments?|bill payments?)\s+(?:and|or)\s+(?:logins?|transfer(?:red|s)?|mfs cash[- ]?outs?|card payments?|bill payments?)\b', re.I)
BINARY = re.compile(r'^(either|both)\b\s*', re.I)
NEGATE = re.compile(r"^it(?: is|'s) not the case that\s*", re.I)
LIST_GROUP = re.compile(r'^(all|any(?: one)?) of (?:these|the following)(?: (?:conditions|things))?\s*:\s*', re.I)
COUNT_GROUP = re.compile(r'^(two|three|four|five|\d+) (?:things|conditions)(?: (?:come together|are met|hold|are true))?\s*:\s*', re.I)
NUMBER_WORDS = {'two': 2, 'three': 3, 'four': 4, 'five': 5}


def split_logic(text):
    protected = [m.span() for pattern in (VALUE_LIST, TYPE_PAIR) for m in pattern.finditer(text)]
    parts, start, depth, connector = [], 0, 0, None
    for match in re.finditer(r'[()]|,\s*|;\s*|\band\b|\bor\b', text, re.I):
        word = match[0].strip().lower()
        if word in ('(', ')'):
            depth += 1 if word == '(' else -1
            if depth < 0:
                raise CompilationError('Unmatched closing parenthesis')
            continue
        if depth or any(a <= match.start() < b for a,b in protected):
            continue
        rest = text[match.end():].lstrip()
        if word == 'or' and re.match(r'(?:at a point of sale|more|less|fewer|older|null|district)\b', rest, re.I):
            continue
        if word == ',' and re.match(r'(?:in the (?:last|previous|past|preceding)|and|or|which (?:is|gives)|ignoring case|includ\w*|exclud\w*|counting|without|with this|this [\w-]+ (?:included|excluded))\b', rest, re.I):
            continue
        prior = text[start:match.start()].strip(' ,')
        if prior:
            parts.append((connector, prior))
            start = match.end()
            connector = {'or':'any','and':'all'}.get(word, 'comma')
    if depth:
        raise CompilationError('Unclosed group')
    tail = text[start:].strip(' ,')
    if tail:
        parts.append((connector, tail))
    return parts


def condition(text, quotes):
    text = text.strip(' ,:;.')
    text = re.sub(r'\bon top of both of those\s+|\bin addition to (?:both|all) of (?:those|these)\s+', '', text, flags=re.I)
    # A comma after a history qualifier resumes the same leaf.
    text = re.sub(r',\s*((?:including|excluding|counting|with) [^,()]+?|this [\w-]+ (?:included|excluded))\s*,\s*(?=is |equals|contains|was |are )', r' \1 ', text, flags=re.I)
    parts = split_logic(text)
    if not parts:
        raise CompilationError('Empty condition')

    def unit(index, phrase):
        phrase = phrase.strip(' ,:;.')
        if (m := NEGATE.match(phrase)):
            node, end = unit(index, phrase[m.end():])
            return ('not', node), end
        if (m := BINARY.match(phrase)):
            mode = 'any' if m[1].lower() == 'either' else 'all'
            left, j = unit(index, phrase[m.end():])
            if j >= len(parts) or parts[j][0] not in (mode, 'comma'):
                raise CompilationError('Binary group missing its second condition')
            right, end = unit(j, parts[j][1])
            return (mode, (left, right)), end
        group = LIST_GROUP.match(phrase)
        count = COUNT_GROUP.match(phrase)
        if group or count:
            m = group or count
            mode = 'any' if group and group[1].lower().startswith('any') else 'all'
            limit = (NUMBER_WORDS.get(count[1].lower()) or int(count[1])) if count else None
            first, j = unit(index, phrase[m.end():])
            children = [first]
            while j < len(parts) and parts[j][0] in ('comma', mode) and (limit is None or len(children) < limit):
                child, j = unit(j, parts[j][1])
                children.append(child)
            if limit and len(children) != limit:
                raise CompilationError('Spoken group has the wrong arity')
            return (mode, tuple(children)), j
        if phrase.startswith('(') and phrase.endswith(')'):
            return condition(phrase[1:-1], quotes), index + 1
        return leaf(phrase, quotes), index + 1

    children = []
    connectors = set()
    i = 0
    while i < len(parts):
        separator, phrase = parts[i]
        if separator in ('all', 'any'):
            connectors.add(separator)
        child, i = unit(i, phrase)
        children.append(child)
    if len(children) == 1:
        return children[0]
    if len(connectors) > 1:
        raise CompilationError('Mixed conjunctions require an explicit group')
    return (next(iter(connectors), 'all'), tuple(children))


def protect_strings(text):
    quotes = []

    def protect(match):
        literal = match[0]
        try:
            value = json.loads(literal)
        except ValueError:
            value = ast.literal_eval(literal)
        quotes.append(value)
        return f'Q{len(quotes) - 1}Q'

    text = re.sub(r'"(?:\\.|[^"\\])*"', protect, text)
    return text.replace('’', "'").replace('–', '-').replace('—', '-'), quotes


def outcome_parts(text):
    outcome = re.search(r'\b(approve|hold|decline)\s+it\b', text, re.I)
    reason = re.search('|'.join(REASONS), text, re.I)
    stop = re.search(r"don'?t check any further rules|do not check any further rules|keep checking the rest", text, re.I)
    if not outcome or not reason or not stop:
        raise CompilationError('Incomplete rule outcome')
    decision = outcome[1].upper()
    freeze = bool(re.search(r'freeze the account', text, re.I)) and decision == 'DECLINE'
    return outcome, decision, REASONS[reason[0].lower()], freeze, not stop[0].lower().startswith('keep')


def compile_text(text):
    text, quotes = protect_strings(text)
    outcome, decision, reason, freeze, stop = outcome_parts(text)
    head = text[:outcome.start()].strip()
    if_match = re.search(r'\b(?:if|when|whenever|provided that)\b', head, re.I)
    if if_match:
        clause = head[if_match.end():]
        clause = re.sub(r'[,; ]+(?:then|please)\s*$', '', clause, flags=re.I)
    else:
        tail = text[outcome.end():]
        when = re.search(r'\b(?:if|when|whenever|provided that)\b', tail, re.I)
        if not when:
            clause = 'always' if re.search(r'\balways\b', text, re.I) else head
        else:
            clause = tail[when.end():]
            clause = re.split(r'\.\s*(?:once|then|if|after|and|keep|don)|[,;]\s*(?:and\s+)?(?:don.?t check|do not check|keep checking|freeze the account)', clause, maxsplit=1, flags=re.I)[0]
            clause = re.split(r'\s+(?:and\s+)?(?:don.?t check any further rules|do not check any further rules|keep checking the rest)', clause, maxsplit=1, flags=re.I)[0]
            clause = re.split(r'\s+(?:as (?:an? )?(?:account takeover|mule activity|social engineering scam|card testing|dormant reactivation)|with no fraud reason)\b', clause, maxsplit=1, flags=re.I)[0]
    return condition(clause, quotes), decision, reason, freeze, stop


@dataclass
class Rules:
    default: dict
    entries: list
    reads: tuple

    def decide(self, facts):
        result = self.default['decision']
        reasons = []
        matched = []
        freeze = False
        for rule_id, when, decision, reason, should_freeze, stop in self.entries:
            if not evaluate(when, facts):
                continue
            if not matched or SEVERITY[decision] > SEVERITY[result]:
                result = decision
            matched.append(rule_id)
            if reason != 'NONE' and reason not in reasons:
                reasons.append(reason)
            freeze |= should_freeze
            if stop:
                break
        return result, reasons or (['NONE'] if matched else [self.default['reason']]), matched, freeze


def assemble(ruleset, compile_rule=compile_text):
    active = sorted((rule for rule in ruleset['rules'] if rule['enabled']),
                    key=lambda rule: (rule['priority'], rule['id']))
    entries = [(rule['id'], *compile_rule(rule['text'])) for rule in active]
    reads = tuple(dict.fromkeys(key for _, when, *_ in entries for key in keywords(when)))
    return Rules(ruleset['default'], entries, reads)
