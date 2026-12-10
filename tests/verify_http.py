"""Run the official sample and adversarial checks against a disposable HTTP service."""

import copy
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path


def use_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class Service:
    def __init__(self, database):
        self.port = use_port()
        self.db = database
        self.process = None

    def start(self):
        env = dict(os.environ, PORT=str(self.port), NIGHT_WATCH_DB=str(self.db), NIGHT_WATCH_MODEL='')
        self.process = subprocess.Popen(
            [sys.executable, 'app.py'], env=env, cwd=Path(__file__).resolve().parents[1],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            try:
                if self.call('GET', '/health') == (200, {'status': 'ok'}):
                    return
            except OSError:
                pass
            if self.process.poll() is not None:
                break
            time.sleep(.04)
        raise RuntimeError('Local service did not become ready')

    def close(self, abrupt=False):
        if self.process and self.process.poll() is None:
            if abrupt:
                self.process.kill()
            else:
                self.process.terminate()
            self.process.wait(timeout=8)

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=8)
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None,
                         {'Content-Type': 'application/json'})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def send(self, event):
        return self.call('POST', '/decide', event)


def confirm(response, status, expected):
    assert response[0] == status, response
    for key, value in expected.items():
        if key == 'explanation':
            assert isinstance(response[1].get(key), str) and response[1][key]
        else:
            assert response[1].get(key) == value, (key, response, expected)


def fixture(session, seq, kind, **fields):
    ts = (datetime.fromisoformat('2026-12-10T23:00:00+06:00') +
          timedelta(seconds=30 * seq)).isoformat()
    return dict(session_id=session, seq=seq, type=kind, ts=ts, received_at=ts, **fields)


def rule(identifier, text):
    return dict(id=identifier, priority=10, enabled=True, text=text)


def verify(service, practice):
    send = service.send
    deliveries = {item['event']['seq']: item for item in practice['deliveries']}
    sample = {}
    with ThreadPoolExecutor() as pool:
        for seq in (1, 2):
            sample[seq] = send(deliveries[seq]['event'])
        later = pool.submit(send, deliveries[4]['event'])
        time.sleep(.065)
        sample[3] = send(deliveries[3]['event'])
        sample[4] = later.result()
        for seq in (5, 6, 7):
            sample[seq] = send(deliveries[seq]['event'])
    for seq, item in deliveries.items():
        confirm(sample[seq], item['status'], item['body'])
    assert send(deliveries[6]['event']) == sample[6]
    conflict = copy.deepcopy(deliveries[6]['event'])
    conflict['amount'] += 1
    assert send(conflict) == (409, {'error': 'PAYLOAD_MISMATCH'})

    def start(session, rules=(), capacity=1):
        config = copy.deepcopy(deliveries[1]['event']['config'])
        config['hold_capacity_per_hour'] = capacity
        config['accounts'].append(dict(account_id='A-114', customer_id='C-114', balance=20000))
        config['rules']['rules'] = list(rules)
        return send(fixture(session, 1, 'SESSION_START', config=config))

    def transfer(session, seq, amount=1000, target='A-114', source='A-113'):
        fields = {key: copy.deepcopy(value) for key, value in deliveries[6]['event'].items()
                  if key not in ('ts', 'received_at', 'session_id', 'seq', 'type')}
        fields.update(amount=amount, account_id=source, rail='INTERNAL')
        fields['counterparty']['account_id'] = target
        if source == 'A-114':
            fields['customer']['id'] = 'C-114'
        return fixture(session, seq, 'TRANSFER', **fields)

    hold = rule('H', 'If the amount is at least 1000 Taka, hold it for the analysts as mule activity and keep checking the rest.')
    decline = rule('D', "If the analysts have confirmed the payee as a fraudster, decline it as mule activity, freeze the account and don't check any further rules.")
    assert start('ledger', [hold])[0] == 200
    held = transfer('ledger', 2, 6000)
    held_response = send(held)
    confirm(held_response, 200, {'decision': 'HOLD', 'balance_after': 74000})
    # Kill the process after a confirmed HOLD. Recovery must preserve the reservation and exact response.
    service.close(abrupt=True)
    service.start()
    assert send(held) == held_response
    confirm(send(fixture('ledger', 3, 'ANALYST_VERDICT', ref_seq=2, verdict='LEGIT')), 200, {'decision': 'ACK'})
    confirm(send(transfer('ledger', 4, 1500)), 200, {
        'decision': 'APPROVE', 'balance_after': 72500, 'reason_codes': ['HOLD_CAPACITY_EXCEEDED'],
    })
    confirm(send(transfer('ledger', 5, 200, target='A-113', source='A-114')), 200, {
        'decision': 'APPROVE', 'balance_after': 27300,
    })
    confirm(send(fixture('ledger', 6, 'ANALYST_VERDICT', ref_seq=4, verdict='FRAUD')), 200, {'decision': 'ACK'})
    default = {'decision': 'APPROVE', 'reason': 'NONE'}
    update = dict(version='R-2', default=default, rules=[decline])
    confirm(send(fixture('ledger', 7, 'RULES_UPDATE', rules=update)), 200, {'decision': 'ACK'})
    bad_update = dict(version='R-3', default=default, rules=[rule('BAD', 'No valid rule here.')])
    invalid_rules = fixture('ledger', 8, 'RULES_UPDATE', rules=bad_update)
    assert send(invalid_rules) == (422, {'error': 'COMPILATION_FAILED'})
    assert send(invalid_rules) == (422, {'error': 'COMPILATION_FAILED'})
    confirm(send(transfer('ledger', 9)), 200, {
        'decision': 'DECLINE', 'facts': {'counterparty.confirmed_fraud': True},
        'actions': [{'type': 'FREEZE', 'account_id': 'A-113'}], 'balance_after': 72700,
    })
    confirm(send(transfer('ledger', 10)), 200, {'decision': 'DECLINE', 'reason_codes': ['ACCOUNT_FROZEN']})

    assert start('gap')[0] == 200
    assert send(transfer('gap', 2, amount=True)) == (400, {'error': 'INVALID_FIELD'})
    started = time.monotonic()
    confirm(send(transfer('gap', 3)), 200, {'decision': 'APPROVE', 'balance_after': 79000})
    elapsed = time.monotonic() - started
    assert 1.4 <= elapsed < 3, elapsed
    assert send(transfer('gap', 2)) == (409, {'error': 'STALE_SEQ'})
    assert send(transfer('gap', 4, target='A-unknown')) == (400, {'error': 'UNKNOWN_ACCOUNT'})
    confirm(send(transfer('gap', 4)), 200, {'decision': 'APPROVE', 'balance_after': 78000})

    assert start('refund', [hold])[0] == 200
    confirm(send(transfer('refund', 2, 3000)), 200, {'decision': 'HOLD', 'balance_after': 77000})
    for seq in (3, 4):
        confirm(send(fixture('refund', seq, 'ANALYST_VERDICT', ref_seq=2, verdict='FRAUD')),
                200, {'decision': 'ACK'})
    confirm(send(transfer('refund', 5, 100)), 200, {'decision': 'APPROVE', 'balance_after': 79900})

    sessions = ('rush-a', 'rush-b')
    for session in sessions:
        assert start(session)[0] == 200
    burst = [transfer(session, seq, amount=3000) for seq in range(2, 32) for session in sessions]
    with ThreadPoolExecutor(max_workers=len(burst)) as pool:
        responses = list(pool.map(send, burst))
    for offset in (0, 1):
        night = responses[offset::2]
        assert all(status == 200 for status, _ in night)
        decisions = [body['decision'] for _, body in night]
        assert decisions == ['APPROVE'] * 26 + ['DECLINE'] * 4, decisions
        assert night[-1][1]['balance_after'] == 2000

    return {
        'practice_matched': len(sample), 'practice': sample,
        'gap_seconds': elapsed, 'hold_after_restart': held_response,
        'concurrent_calls': len(burst), 'burst_approved': 52, 'burst_declined': 8,
        'verified': ['duplicate replay', 'payload conflict', 'validation retry', 'session isolation',
                     'stale sequence', 'hold capture', 'hold refund', 'capacity', 'failed rules update',
                     'payee fraud and freeze', 'unclean restart'],
    }


def main():
    with tempfile.TemporaryDirectory(prefix='night-watch-test-') as temp:
        service = Service(Path(temp) / 'test.sqlite3')
        try:
            service.start()
            result = verify(service, json.loads(Path(sys.argv[1]).read_text()))
        finally:
            service.close()
    print(f'Official practice: {result["practice_matched"]}/7 responses match (explanations checked for presence).')
    print(f'Stress: {result["concurrent_calls"]} calls, {result["burst_approved"]} approvals, {result["burst_declined"]} declines.')
    print(f'Gap: {result["gap_seconds"]:.2f}s. Passed: {", ".join(result["verified"])}.')
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
