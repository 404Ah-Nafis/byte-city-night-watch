"""Publish immutable per-session revisions and acknowledge only the winning revision."""
import asyncio
import hashlib
import json
import logging
import os
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass
from datetime import datetime

from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from app import Night, error, invalid_constant
from validation import Reject, validate


class BlobJournal:
    """New revision paths are write-once. An occupied slot forces a read and retry."""
    async def read(self, key, revision):
        from vercel import blob
        try:
            result = await blob.get_blob(self.path(key, revision), access='private')
        except blob.BlobNotFoundError:
            return None
        return json.loads(result.body)

    @staticmethod
    def path(key, revision):
        return f'nights/v1/{key}/{revision:010d}.json'

    async def append(self, key, revision, state):
        from vercel import blob
        payload = json.dumps(state, separators=(',', ':'), ensure_ascii=True).encode()
        try:
            await blob.put_blob(self.path(key, revision), payload, access='private',
                                add_random_suffix=False, allow_overwrite=False,
                                content_type='application/json')
        except blob.BlobError:
            # Also handles an ambiguous write acknowledgment. Only an existing,
            # readable winning record permits recovery from a write failure.
            if await self.read(key, revision) is not None:
                return False
            raise
        return True


@dataclass
class Claim:
    seq: int
    digest: str
    event: dict | None
    invalid: str | None
    arrived: float
    result: asyncio.Future


def prepare(raw):
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=True,
                                      separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    try:
        evt, _ = validate(raw)
        invalid = None
    except Reject as exc:
        evt, invalid = None, str(exc)
    return Claim(raw.get('seq'), digest, evt, invalid, time.time(), asyncio.get_running_loop().create_future())


async def plan(previous, claims, now):
    # A candidate revision is private to this attempt. A lost write race cannot
    # mutate the cached, committed state or respond with an uncommitted decision.
    history = list(previous['history']) if previous else []
    waiting = dict(previous['waiting']) if previous else {}
    night = None
    if history:
        night = Night(history[0][1]['config'], None)
        for digest, event, response, compiled in history:
            night.restore(digest, event, response, compiled)
    changed = False
    answers = {}

    async def drain(clock):
        nonlocal changed
        while waiting:
            key = str(night.next_seq)
            if key not in waiting:
                oldest = min(row[2] for row in waiting.values())
                if clock < oldest + night.gap_seconds:
                    break
                night.next_seq = min(map(int, waiting))
                key = str(night.next_seq)
            fingerprint, evt, _ = waiting.pop(key)
            response = await night.process(evt, datetime.fromisoformat(evt['ts']))
            compiled = asdict(night.rules) if evt['type'] in ('SESSION_START','RULES_UPDATE') and response[0] == 200 else None
            history.append([fingerprint, evt, response, compiled])
            night.done[evt['seq']] = fingerprint, response
            night.next_seq = evt['seq'] + 1
            changed = True

    for i, claim in enumerate(claims):
        if night:
            await drain(claim.arrived)
        seq = claim.seq
        entry = night.done.get(seq) if night else None
        pending = waiting.get(str(seq))
        if entry or pending:
            if (entry or pending)[0] != claim.digest:
                answers[i] = error(409, 'PAYLOAD_MISMATCH')
            elif entry:
                answers[i] = entry[1]
            continue
        if claim.invalid:
            answers[i] = error(400, claim.invalid)
            continue
        evt = claim.event
        if night is None:
            if evt['type'] != 'SESSION_START':
                answers[i] = error(400, 'UNKNOWN_SESSION')
                continue
            night = Night(evt['config'], None)
        if seq < night.next_seq:
            answers[i] = error(409, 'STALE_SEQ')
            continue
        account_error = night.verify_accounts(evt)
        if account_error:
            answers[i] = account_error
            continue
        waiting[str(seq)] = [claim.digest, evt, claim.arrived]
        changed = True
    if night:
        await drain(now)
        for i, claim in enumerate(claims):
            if i not in answers and claim.seq in night.done:
                answers[i] = night.done[claim.seq][1]
    return {'history':history, 'waiting':waiting}, answers, changed


class Coordinator:
    def __init__(self, journal):
        self.journal = journal
        self.batches = {}
        self.cache = OrderedDict()

    def remember(self, key, version, state):
        self.cache[key] = version, state
        self.cache.move_to_end(key)
        if len(self.cache) > 64:
            self.cache.popitem(last=False)

    async def latest(self, key):
        # Revisions are contiguous. Find the tail logarithmically after a cold start.
        version, state = self.cache.get(key, (0, None))
        origin = version
        step = 1
        while True:
            probe = origin + step
            candidate = await self.journal.read(key, probe)
            if candidate is None:
                upper = probe
                break
            version, state = probe, candidate
            step *= 2
        while version + 1 < upper:
            mid = (version + upper) // 2
            candidate = await self.journal.read(key, mid)
            if candidate is None:
                upper = mid
            else:
                version, state = mid, candidate
        if state is not None:
            self.remember(key, version, state)
        return version, state

    async def submit(self, sid, claim):
        key = hashlib.sha256(sid.encode('utf-8',errors='surrogatepass')).hexdigest()
        if key in self.batches:
            self.batches[key].append(claim)
        else:
            self.batches[key] = [claim]
            asyncio.create_task(self.run(key))
        return await asyncio.shield(claim.result)

    async def run(self, key):
        queue = self.batches[key]
        try:
            while queue:
                await asyncio.sleep(.003)
                version, state = await self.latest(key)
                count = len(queue)
                batch = queue[:count]
                updated, replies, changed = await plan(state, batch, time.time())
                if changed:
                    if not await self.journal.append(key, version+1, updated):
                        continue
                    self.remember(key, version+1, updated)
                for i, reply in replies.items():
                    batch[i].result.set_result(reply)
                queue[:count] = [claim for claim in batch if not claim.result.done()]
                if queue and not changed:
                    await asyncio.sleep(.030)
        except Exception as exc:
            logging.getLogger('night_watch').error('Shared journal failed (%s)', type(exc).__name__)
            for claim in queue:
                if not claim.result.done():
                    claim.result.set_result(error(503, 'SERVICE_UNAVAILABLE'))
        finally:
            self.batches.pop(key,None)


def create_shared_app(journal=None):
    coord = Coordinator(journal or BlobJournal())

    async def health(request):
        if journal is None and not (os.getenv('BLOB_READ_WRITE_TOKEN') or os.getenv('BLOB_STORE_ID')):
            return JSONResponse({'status':'unavailable'},status_code=503)
        return JSONResponse({'status':'ok'})

    async def decide(request):
        try:
            raw = json.loads(await request.body(), parse_constant=invalid_constant)
            if not isinstance(raw,dict):
                raise ValueError()
            claim = prepare(raw)
        except (ValueError,RecursionError):
            return JSONResponse({'error':'MALFORMED_JSON'},status_code=400)
        if type(raw.get('session_id')) is not str or type(raw.get('seq')) is not int:
            return JSONResponse({'error':claim.invalid or 'INVALID_FIELD'},status_code=400)
        status, body = await coord.submit(raw['session_id'],claim)
        return JSONResponse(body,status_code=status)

    async def home(request):
        return HTMLResponse(
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Night Watch API</title><main><h1>Night Watch API</h1>'
            '<p>Byte City banking transaction decisions.</p>'
            '<p><a href="/health">Check API health</a></p>'
            '<p>Submit a Night Watch event as JSON to <code>POST /decide</code>.</p>'
            '</main></html>'
        )

    return Starlette(routes=[
        Route('/', home),
        Route('/health', health),
        Route('/decide', decide, methods=['POST']),
        Route('/api/index', health),
        Route('/api/index', decide, methods=['POST']),
    ])


app = create_shared_app()
