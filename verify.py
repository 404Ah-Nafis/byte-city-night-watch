"""Verify isolated local sessions or replay Night 0 against a deployed HTTPS service."""
import argparse
import json
import math
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from tests.practice import replay
from tests.test_service import TIME_OBS
from tests.wire import Client, ROWS, Service, check
from tests.verify_http import verify as original_verifier
from tests.practice import FIXTURE


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--smoke',metavar='BASE_URL',help='Run health and Night 0 in a fresh session on this URL')
    parser.add_argument('--json',type=Path,metavar='OUTPUT',help='Write timing and response evidence')
    args=parser.parse_args()
    begin=time.monotonic()
    if args.smoke:
        client=Client(args.smoke)
        check(client.request(method='GET',path='/health'),200,{'status':'ok'})
        report={'practice':replay(client,unique=True)}
    else:
        # The shipped deterministic path remains testable in a developer shell with model settings.
        os.environ.pop('NIGHT_WATCH_MODEL',None)
        suite=unittest.defaultTestLoader.discover('tests',top_level_dir='.')
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():
            return 1
        with tempfile.TemporaryDirectory() as tmp:
            service=Service(Path(tmp)/'test.sqlite')
            try:
                t=time.monotonic()
                service.start()
                ready=(time.monotonic()-t)*1000
                client=Client(f'http://127.0.0.1:{service.port}')
                health=client.request(method='GET',path='/health')
                check(health,200,{'status':'ok'})
                practice=replay(client)
            finally:
                service.close()
            baseline=Service(Path(tmp)/'legacy.sqlite')
            try:
                baseline.start()
                retained=original_verifier(baseline,json.loads(FIXTURE.read_text()))
            finally:
                baseline.close()
        durations=sorted(r['ms'] for r in ROWS if r['method']=='POST')
        report={'test_methods':result.testsRun,'health':health[:2], 'cold_ready_ms':round(ready,2),
                'practice':practice,'adversarial':TIME_OBS,'timed_posts':len(durations),
                'p50_ms':round(durations[math.ceil(len(durations)*.50)-1],2),
                'p95_ms':round(durations[math.ceil(len(durations)*.95)-1],2),'max_ms':round(max(durations),2),
                'retained':{k:v for k,v in retained.items() if k not in ('practice','hold_after_restart')}}
    report['total_seconds']=round(time.monotonic()-begin,3)
    if args.json:
        args.json.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v if k!='practice' else {x:y for x,y in v.items() if x!='trace'} for k,v in report.items()},indent=2))
    return 0

if __name__=='__main__':
    sys.exit(main())
