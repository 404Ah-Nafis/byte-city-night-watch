"""Replay the organizer's explicit wave order and record actual HTTP evidence."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

from tests.wire import Client, check

FIXTURE=Path(__file__).with_name('fixtures')/'Night_Watch_Night_0.json'


def replay(client, unique=False):
    spec=json.loads(FIXTURE.read_text())
    deliveries=spec['deliveries']
    if unique:
        session='smoke-'+uuid4().hex
        for row in deliveries:
            row['event']['session_id']=session
    by_seq={r['event']['seq']:r for r in deliveries}
    start=monotonic()
    trace=[]
    responses={}
    def stamp(action,seq,**fields):
        trace.append(dict(at_ms=round((monotonic()-start)*1000,2), action=action, seq=seq, **fields))

    def receive(seq,result):
        responses[seq]=result
        expected=dict(by_seq[seq]['body'])
        expected.pop('explanation',None)
        body=check(result,by_seq[seq]['status'],expected)
        if by_seq[seq]['event']['type']=='TRANSFER':
            explanation=body['explanation']
            assert body['decision'] in explanation and all(key in explanation for key in body['matched_rules'])
            assert all(name in explanation for name in body.get('facts',{}))
        stamp('response',seq,status=result[0],body=body,sha256=hashlib.sha256(result[2]).hexdigest())

    seen_blocks=set()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for row in deliveries:
            seq=row['event']['seq']
            if row['wave']=='seq':
                stamp('send',seq)
                receive(seq,client.request(row['event']))
                continue
            block=row['block']
            if block in seen_blocks:
                continue
            seen_blocks.add(block)
            order=spec['waves'][block]['order']
            futures=[]
            for i,seq in enumerate(order):
                sent=Event()
                stamp('send',seq)
                future=pool.submit(client.request,by_seq[seq]['event'],sent=sent)
                assert sent.wait(timeout=1)
                futures.append((seq,future))
                if i<len(order)-1:
                    sleep(.050)
                    assert not future.done(), 'Out-of-order delivery returned before predecessor'
                    stamp('pending',seq)
            for seq,future in futures:
                receive(seq,future.result())
    original=next(r for r in deliveries if r['event']['type']=='TRANSFER')
    seq=original['event']['seq']
    again=client.request(original['event'])
    assert again==responses[seq], 'Stored HTTP body differs from original'
    stamp('replay',seq,status=again[0],sha256=hashlib.sha256(again[2]).hexdigest(),bytes=len(again[2]))
    return {'session':original['event']['session_id'],'matched':len(responses),
            'elapsed_ms':round((monotonic()-start)*1000,2),'trace':trace}
