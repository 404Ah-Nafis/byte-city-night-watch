"""HTTP endpoints and the ordered, single-process ledger for a banking night."""

import asyncio
import hashlib
import json
import logging
import os
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from compiler import compile_ruleset
from facts import BUILTINS, FEATURES, History, IN, OUT
from journal import Journal
from rules import CompilationError, Rules
from validation import Reject, validate

LOGGER = logging.getLogger('night_watch')
ACK = {'decision': 'ACK', 'reason_codes': ['NONE'], 'matched_rules': [], 'actions': []}


def error(status, code):
    return status, {'error': code}


@dataclass
class Delivery:
    event: dict
    ts: datetime
    identity: bytes
    arrived: float
    result: asyncio.Future


class Night:
    def __init__(self, config, journal):
        self.journal = journal
        self.balances = {row['account_id']: row['balance'] for row in config['accounts']}
        self.owners = {row['account_id']: row['customer_id'] for row in config['accounts']}
        self.hold_capacity = config['hold_capacity_per_hour']
        self.gap_seconds = config['gap_timeout_ms'] / 1000
        self.frozen = set()
        self.fraud = set()
        self.open_holds = {}
        self.holds_per_hour = Counter()
        self.transfers = {}
        self.history = History()
        self.rules = Rules(config['rules']['default'], [], ())
        self.done = {}
        self.pending = {}
        self.next_seq = 1
        self.changed = asyncio.Event()
        self.worker = None

    @staticmethod
    def destination(event):
        if event['type'] == 'TRANSFER' and event.get('rail') == 'INTERNAL':
            return event['counterparty']['account_id']
        return None

    def verify_accounts(self, event):
        if event['type'] not in OUT + IN:
            return None
        account = event['account_id']
        target = self.destination(event)
        if account not in self.balances or (target is not None and target not in self.balances):
            return error(400, 'UNKNOWN_ACCOUNT')
        if self.owners[account] != event['customer']['id'] or target == account:
            return error(400, 'INVALID_FIELD')
        return None

    def money(self, event, ts):
        account, amount = event['account_id'], event['amount']
        starting = self.balances[account]
        matched, actions, visible = [], [], None
        if event['type'] in IN:
            decision, reasons = 'APPROVE', ['NONE']
            explanation = f'Credited {amount} Taka to {account}.'
        elif account in self.frozen:
            decision, reasons = 'DECLINE', ['ACCOUNT_FROZEN']
            explanation = 'The source account is frozen.'
        elif starting < amount:
            decision, reasons = 'DECLINE', ['INSUFFICIENT_FUNDS']
            explanation = f'The available balance of {starting} Taka is less than {amount} Taka.'
        else:
            read = {name: self.history.read(name, event, ts, starting, self.fraud)
                    for name in self.rules.reads}
            visible = {name: value for name, value in read.items() if name in BUILTINS or (name.startswith('f.') and name[2:] in FEATURES)}
            decision, reasons, matched, freeze = self.rules.decide(read)
            hour = ts.replace(minute=0, second=0, microsecond=0)
            capacity_override = decision == 'HOLD' and self.holds_per_hour[hour] >= self.hold_capacity
            if capacity_override:
                decision, reasons = 'APPROVE', ['HOLD_CAPACITY_EXCEEDED']
            if decision == 'DECLINE' and freeze:
                actions = [{'type': 'FREEZE', 'account_id': account}]
            origin = ', '.join(matched) if matched else 'the ruleset default'
            explanation = f"{decision} by {origin}. Reasons: {', '.join(reasons)}."
            if capacity_override:
                explanation = f'{origin} called for a hold. The analyst capacity for this hour was exhausted, so the payment was approved.'
            if visible:
                explanation += ' Facts: ' + json.dumps(visible, ensure_ascii=False) + '.'
            if actions:
                explanation += f' Froze {account}.'
        self.apply_money(event, ts, decision, actions)
        response = dict(decision=decision, reason_codes=reasons, matched_rules=matched,
                        actions=actions, balance_after=self.balances[account], explanation=explanation)
        if visible is not None:
            response['facts'] = visible
        return 200, response

    def apply_money(self, event, ts, decision, actions):
        kind, account, amount = event['type'], event['account_id'], event['amount']
        target = self.destination(event)
        if kind == 'TRANSFER':
            self.transfers[event['seq']] = event['counterparty']['account_id']
        for action in actions:
            self.frozen.add(action['account_id'])
        if kind in IN:
            self.balances[account] += amount
        elif decision in ('APPROVE', 'HOLD'):
            self.balances[account] -= amount
            if decision == 'HOLD':
                hour = ts.replace(minute=0, second=0, microsecond=0)
                self.holds_per_hour[hour] += 1
                self.open_holds[event['seq']] = (account, amount, target)
            elif target is not None:
                self.balances[target] += amount

    def restore(self, digest, event, response, rules):
        ts = datetime.fromisoformat(event['ts'])
        kind = event['type']
        if rules is not None:
            self.rules = Rules(**rules)
        if kind in OUT + IN:
            self.apply_money(event, ts, response[1]['decision'], response[1]['actions'])
        elif kind == 'ANALYST_VERDICT':
            self.verdict(event)
        self.history.add(event, ts)
        self.done[event['seq']] = (digest, response)
        self.next_seq = event['seq'] + 1

    def verdict(self, event):
        ref = event['ref_seq']
        hold = self.open_holds.pop(ref, None)
        fraud = event['verdict'] == 'FRAUD'
        if hold:
            account, amount, destination = hold
            if fraud:
                self.balances[account] += amount
            elif destination is not None:
                self.balances[destination] += amount
        if fraud and ref in self.transfers:
            self.fraud.add(self.transfers[ref])

    async def process(self, event, ts):
        kind = event['type']
        result = (200, ACK)
        if kind in OUT + IN:
            result = self.money(event, ts)
        elif kind == 'ANALYST_VERDICT':
            self.verdict(event)
        elif kind in ('SESSION_START', 'RULES_UPDATE'):
            ruleset = event['config']['rules'] if kind == 'SESSION_START' else event['rules']
            try:
                self.rules = await compile_ruleset(ruleset)
            except (CompilationError, ValueError, SyntaxError) as exc:
                LOGGER.warning('Could not compile ruleset %s: %s', ruleset['version'], exc)
                result = error(422, 'COMPILATION_FAILED')
        self.history.add(event, ts)
        return result

    async def drain(self):
        loop = asyncio.get_running_loop()
        while self.pending:
            if self.journal.failed:
                self.fail_pending()
                return
            first = self.pending.get(self.next_seq)
            if first is None:
                earliest = min(item.arrived for item in self.pending.values())
                remaining = earliest + self.gap_seconds - loop.time()
                if remaining > 0:
                    self.changed.clear()
                    try:
                        await asyncio.wait_for(self.changed.wait(), remaining)
                    except TimeoutError:
                        pass
                    continue
                self.next_seq = min(self.pending)
                first = self.pending[self.next_seq]
            seq = self.next_seq
            try:
                result = await self.process(first.event, first.ts)
                if self.journal.failed:
                    self.fail_pending()
                    return
                records_rules = result[0] == 200 and first.event['type'] in ('SESSION_START', 'RULES_UPDATE')
                self.journal.append(first.event, first.identity, result, asdict(self.rules) if records_rules else None)
            except Exception:
                LOGGER.exception('Unable to commit sequence %d; restart is required', seq)
                self.journal.failed = True
                self.fail_pending()
                return
            self.done[seq] = (first.identity, result)
            self.next_seq += 1
            del self.pending[seq]
            first.result.set_result(result)

    def fail_pending(self):
        for item in self.pending.values():
            item.result.set_result(error(503, 'SERVICE_UNAVAILABLE'))
        self.pending.clear()

    async def enqueue(self, event, ts, identity):
        seq = event['seq']
        now = asyncio.get_running_loop().time()
        # A predecessor arriving after an expired deadline is already stale,
        # even if its socket callback ran before the worker's timer callback.
        if self.pending and self.next_seq not in self.pending:
            oldest = min(item.arrived for item in self.pending.values())
            if now >= oldest + self.gap_seconds:
                self.next_seq = min(self.pending)
        if seq in self.done:
            original, result = self.done[seq]
            return result if identity == original else error(409, 'PAYLOAD_MISMATCH')
        if seq in self.pending:
            item = self.pending[seq]
            if identity != item.identity:
                return error(409, 'PAYLOAD_MISMATCH')
            return await asyncio.shield(item.result)
        if seq < self.next_seq:
            return error(409, 'STALE_SEQ')
        account_error = self.verify_accounts(event)
        if account_error:
            return account_error
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        self.pending[seq] = Delivery(event, ts, identity, now, result)
        self.changed.set()
        if self.worker is None or self.worker.done():
            self.worker = asyncio.create_task(self.dain()) if False else asyncio.create_task(self.drain())
        return await asyncio.shield(result)


def invalid_constant(value):
    raise ValueError(f'Invalid JSON constant: {value}')


async def health(request):
    if request.app.state.journal.failed:
        return JSONResponse({'status': 'unavailable'}, status_code=503)
    return JSONResponse({'status': 'ok'})


async def decide(request):
    journal = request.app.state.journal
    if journal.failed:
        return JSONResponse({'error': 'SERVICE_UNAVAILABLE'}, status_code=503)
    try:
        raw = json.loads(await request.body(), parse_constant=invalid_constant)
        if not isinstance(raw, dict):
            raise ValueError('Expected an object')
        identity = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=True,
                                             separators=(',', ':'), allow_nan=False).encode()).digest()
    except (ValueError, RecursionError):
        return JSONResponse({'error': 'MALFORMED_JSON'}, status_code=400)
    sessions = request.app.state.sessions
    sid, seq = raw.get('session_id'), raw.get('seq')
    if type(sid) is str and type(seq) is int and sid in sessions:
        night = sessions[sid]
        previous = night.done.get(seq)
        waiting = night.pending.get(seq)
        original = previous[0] if previous else waiting.identity if waiting else None
        if original is not None and identity != original:
            return JSONResponse({'error': 'PAYLOAD_MISMATCH'}, status_code=409)
    try:
        event, ts = validate(raw)
    except Reject as rejected:
        return JSONResponse({'error': str(rejected)}, status_code=400)
    session = event['session_id']
    night = sessions.get(session)
    if night is None:
        if event['type'] != 'SESSION_START':
            return JSONResponse({'error': 'UNKNOWN_SESSION'}, status_code=400)
        night = sessions[session] = Night(event['config'], journal)
    status, body = await night.enqueue(event, ts, identity)
    return JSONResponse(body, status_code=status)


def create_app():
    @asynccontextmanager
    async def lifespan(service):
        journal = Journal(os.getenv('NIGHT_WATCH_DB', 'data/night-watch.sqlite3'))
        sessions = {}
        try:
            for digest, event, response, rules in journal.load():
                session = event['session_id']
                if session not in sessions:
                    sessions[session] = Night(event['config'], journal)
                sessions[session].restore(digest, event, response, rules)
            service.state.journal = journal
            service.state.sessions = sessions
            yield
        finally:
            journal.close()

    return Starlette(
        routes=[Route('/health', health), Route('/decide', decide, methods=['POST'])],
        lifespan=lifespan,
    )


if os.getenv('VERCEL') == '1' or os.getenv('BLOB_READ_WRITE_TOKEN') or os.getenv('BLOB_STORE_ID'):
    from starlette.routing import Mount

    async def vercel_app(scope, receive, send):
        from shared_ledger import app as shared_app

        if scope['type'] == 'http' and scope['path'].rstrip('/') == '/api/index':
            route = {'GET': '/health', 'POST': '/decide'}.get(scope['method'])
            if route:
                scope = {
                    **scope,
                    'path': route,
                    'raw_path': route.encode('ascii'),
                    'root_path': '',
                }

        await shared_app(scope, receive, send)

    app = Starlette(routes=[Mount('/', app=vercel_app)])
else:
    app = create_app()


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=int(os.getenv('PORT', '8000')), workers=1)
