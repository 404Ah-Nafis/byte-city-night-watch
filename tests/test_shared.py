"""Exercise concurrent HTTP clients on two independent application processes."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import TestCase

from shared_ledger import create_shared_app
from tests.wire import Client, ACK, check, event, money, start
from tests.verify_http import use_port


class LocalRevisionStore:
    """Test double for immutable creation and strongly consistent reads."""
    def __init__(self, path):
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.execute('CREATE TABLE IF NOT EXISTS revisions(k TEXT,v INT,s TEXT,PRIMARY KEY(k,v))')

    async def read(self,key,revision):
        row=self.conn.execute('SELECT s FROM revisions WHERE k=? AND v=?',(key,revision)).fetchone()
        return json.loads(row[0]) if row else None

    async def append(self,key,revision,state):
        result=self.conn.execute('INSERT OR IGNORE INTO revisions VALUES(?,?,?)',(key,revision,json.dumps(state)))
        return result.rowcount==1


class SharedHTTP(TestCase):
    def test_two_processes_rush_pending_and_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            processes=[]
            def worker():
                port=use_port()
                process=subprocess.Popen([sys.executable,'-m','tests.test_shared',temp+'/journal.sqlite',str(port)],
                                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                processes.append(process)
                c=Client(f'http://127.0.0.1:{port}')
                for _ in range(150):
                    try:
                        check(c.request(method='GET',path='/health'),200,{'status':'ok'})
                        return c
                    except OSError:
                        time.sleep(.025)
                self.fail('HTTP worker did not start')
            try:
                a,b=worker(),worker()
                sid='shared-http'
                check(a.request(start(sid,balance=1000)),200,ACK)
                fourth=event(sid,4,'BILL_PAY',amount=100)
                with ThreadPoolExecutor(max_workers=40) as pool:
                    ready=threading.Event()
                    pending=pool.submit(a.request,fourth,sent=ready)
                    self.assertTrue(ready.wait(1))
                    time.sleep(.04)
                    check(b.request(dict(fourth,amount=60)),409,{'error':'PAYLOAD_MISMATCH'})
                    dup=pool.submit(b.request,fourth)
                    check(b.request(event(sid,2,'BILL_PAY',amount=-1)),400,{'error':'INVALID_FIELD'})
                    check(b.request(event(sid,2,'BILL_PAY',amount=100)),200,money('APPROVE',900,facts={}))
                    check(a.request(event(sid,3,'BILL_PAY',amount=100)),200,money('APPROVE',800,facts={}))
                    check(pending.result(),200,money('APPROVE',700,facts={}))
                    self.assertEqual(dup.result(),pending.result())
                    rush=[(seq,pool.submit((a if seq%2 else b).request,event(sid,seq,'BILL_PAY',amount=50))) for seq in range(34,4,-1)]
                    for seq,f in rush:
                        expected=money('APPROVE',700-50*(seq-4),facts={}) if seq<=18 else money('DECLINE',0,reason=['INSUFFICIENT_FUNDS'])
                        check(f.result(),200,expected)
                for p in processes:
                    p.kill()
                    p.wait(timeout=4)
                cold=worker()
                self.assertEqual(cold.request(fourth),pending.result())
                check(cold.request(event(sid,35,'SALARY_CREDIT',amount=6)),200,money('APPROVE',6))
            finally:
                for p in processes:
                    if p.poll() is None:
                        p.terminate()
                        p.wait(timeout=4)


if __name__=='__main__':
    import uvicorn
    uvicorn.run(create_shared_app(LocalRevisionStore(sys.argv[1])),host='127.0.0.1',port=int(sys.argv[2]))
