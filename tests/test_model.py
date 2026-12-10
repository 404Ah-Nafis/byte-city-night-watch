"""Exercise the optional transport using only a loopback stub and a dummy key."""
import asyncio
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from compiler import compile_ruleset
from rules import CompilationError
from tests.wire import rule, rules

TEXT = 'If the uncommitted funds is at least 10, hold it as mule activity and keep checking the rest.'


class ModelFallback(IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls=[]
        self.delay=0
        self.reply={'fact':'account.balance','op':'gte','value':10}
        model=self
        class Endpoint(BaseHTTPRequestHandler):
            def do_POST(self):
                req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                model.calls.append(req)
                time.sleep(model.delay)
                body=json.dumps({'choices':[{'message':{'content':json.dumps({'rules':[{'when':model.reply}]})}}]}).encode()
                self.send_response(200)
                self.end_headers()
                try:
                    self.wfile.write(body)
                except BrokenPipeError:
                    pass

            def log_message(self,*args):
                pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Endpoint)
        server.daemon_threads=True
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        settings=patch.dict(os.environ,{'NIGHT_WATCH_MODEL':'local-test','OPENAI_API_KEY':'test-only',
                                       'NIGHT_WATCH_MODEL_BASE':f'http://127.0.0.1:{server.server_port}'})
        settings.start()
        self.addCleanup(settings.stop)

    async def test_known_local_and_optional_translation(self):
        known=rule('K','If the amount is at least 20, hold it as card testing and keep checking the rest.')
        await compile_ruleset(rules(known))
        undefined=rule('R','If the account risk rating is at least 10, decline it as mule activity and keep checking the rest.')
        self.assertEqual((await compile_ruleset(rules(undefined))).reads,('unknown.risk_score',))
        self.assertEqual(self.calls,[])
        # Use an unfamiliar synonym for a known built-in.
        text='If the uncommitted funds are at least 10, hold it as mule activity and keep checking the rest.'
        compiled=await compile_ruleset(rules(rule('U',text),known))
        self.assertEqual(len(self.calls),1)
        self.assertEqual(json.loads(self.calls[0]['messages'][1]['content']),[text])
        facts={'event.amount':2,'account.balance':10}
        self.assertEqual(compiled.decide(facts),('HOLD',['MULE_ACTIVITY'],['U'],False))
        self.assertEqual(compiled.decide(facts),compiled.decide(dict(facts)))

    async def test_deadline_and_invalid_model_ast(self):
        self.delay=2
        before=time.monotonic()
        compiled=await compile_ruleset(rules(rule('U',TEXT)))
        self.assertLess(time.monotonic()-before,1.55)
        self.assertEqual(compiled.decide({'unknown.fact':None})[0],'APPROVE')
        self.delay=0
        self.reply={'fact':'event.amount','op':'gte','value':True}
        compiled=await compile_ruleset(rules(rule('U',TEXT)))
        self.assertEqual(compiled.reads,('unknown.fact',))
