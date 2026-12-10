# Byte City Night Watch

A stateful decision API for the RUET CSE Fest 2K27 preliminary. The default configuration compiles the risk desk’s English locally and needs no API key. Every decision follows the session’s live rules and the published banking pipeline.

**[Open the live transfer desk](https://byte-city-night-watch-plum.vercel.app/) · [Check API health](https://byte-city-night-watch-plum.vercel.app/health)**

## Investigate a payment case

Open the live operations desk and select a case. All accounts and events are fictional. The desk sends the events to the deployed API and displays the returned decisions and matched rules.

| Case | What to try | What to inspect |
| --- | --- | --- |
| Analyst review | Start with ৳8,000 and enter ৳5,000 followed by ৳1,000 | The first transfer is held for review. The second is approved, leaving ৳2,000 available. |
| Account takeover | Report a SIM replacement ten minutes before the first payment to a new payee | The API declines the transfer and freezes the source account. |
| Routine payments | Run the same amounts without a SIM replacement | Inspect approved transfers and declines for insufficient funds. |

In analyst review, **Mark fraud & refund** sends an analyst verdict to the API and restores the held amount to the displayed available balance. **Confirm legitimate** settles the reservation. Review runs use separate sessions so different verdicts can be tested independently. The audit trail includes the ordered events, HTTP responses and reviewer verdicts. Download the JSON case file for replay or inspection.

## Shift handoff

Add an analyst note beneath the audit trail and choose **Save case snapshot**. The **Casebook** retains the snapshot in this browser across reloads. Filter for pending reviews and open a case to inspect its timeline, balance and handoff note. Save again after a verdict to update the snapshot. For a portable copy, download the JSON case file with the note.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check service availability |
| POST | `/decide` | Submit one JSON event. Start a new session with `SESSION_START` at sequence 1. |

The Vercel deployment uses a private Blob journal shared across function instances. Local and single-worker Docker deployments use SQLite.

## Run and verify

From the project root, use CPython 3.12. The verifier starts disposable services on loopback, sends real HTTP requests and kills processes during recovery tests.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python verify.py --json /tmp/night-watch-results.json
python app.py
```

`GET /health` returns HTTP 200 and `{"status":"ok"}`. Send event objects to `POST /decide`. The default port is 8000. The included official fixture supplies the graded sample responses and the order of its concurrent wave. Independent fixtures exercise all 49 history features, eight built-ins and 36 event-field names. The detailed mapping from contest dimensions to tests is in the accompanying verification report.

## Reproduce the archived release or deploy with Docker

The release ZIP contains source files at its root and a portable Git history. Before the contest lock, create an empty contest repository on GitHub and set `REPO_URL` to its clone URL. From the extracted directory run these commands. They preserve the tested commit and its history.

```sh
git clone -b main ./night-watch-history.bundle ../night-watch-release
cd ../night-watch-release
git remote set-url origin "$REPO_URL"
git push -u origin main
git rev-parse HEAD
```

For a Docker-capable Linux VPS, point a DNS name at its public IP and allow inbound TCP 80 and 443. Set `DOMAIN` to that name and `REPO_URL` to the published repository URL. Set `TESTED_COMMIT` to the full hash in the verification report. On the VPS run the following from an empty working directory.

```sh
git clone "$REPO_URL" night-watch
cd night-watch
git checkout --detach "$TESTED_COMMIT"
test "$(git rev-parse HEAD)" = "$TESTED_COMMIT" || exit 1
docker build -t "night-watch:$TESTED_COMMIT" .
docker network create night-watch-net
docker run -d --name night-watch --restart unless-stopped --network night-watch-net \
  -v night-watch-data:/var/lib/night-watch "night-watch:$TESTED_COMMIT"
docker run -d --name night-watch-https --restart unless-stopped --network night-watch-net \
  -p 80:80 -p 443:443 -v night-watch-tls:/data -v night-watch-proxy:/config \
  caddy:2 caddy reverse-proxy --from "$DOMAIN" --to night-watch:8000
```

From the prepared Python environment on your own machine, run `python verify.py --smoke "https://$DOMAIN"`. It checks public health, all seven official deliveries and byte-identical replay in a newly generated session. Submit the HTTPS base URL, repository URL, deployed hash and demo through the organizers’ form by **10 December 2026, 10 PM Bangladesh time**. All commits and deployments must precede the lock. The statement’s evaluation ends **12 December at 10 PM**. The general festival rulebook asks teams to keep the service online and unchanged through the announcement on **14 December at 10 PM**.

## State and rule interpretation

In the SQLite deployment, one Uvicorn process owns the session queues. Many nights can wait independently. Each accepted sequence commits its normalized event, original payload digest, exact response and any compiled replacement rules to SQLite before the HTTP reply. A restart rebuilds balances, freezes, open holds, history and completed sequence positions from that journal. Unacknowledged requests can be retried. Run one replica and one worker with a durable volume and sleep disabled. Outside Docker the database defaults to `data/night-watch.sqlite3`; override with `NIGHT_WATCH_DB`.

Rule order is ascending priority, then Unicode code-point ID. Enabled rules contribute all their fact reads even after a stop match. The supplied PDFs leave conflict resolution among simultaneous matches open. This build uses the strongest matching decision (DECLINE, HOLD, APPROVE), distinct fraud reasons in first-match order and NONE if every matching reason is NONE. A gap deadline starts when a later valid request first exposes a hole. Expiry advances to the lowest buffered sequence. Duplicate identity includes every field and ignores object-key order. The input contract supplies increasing event timestamps and stable customer profiles. For two cross-type feature definitions, a supplied integer amount on a login and a supplied string device ID on an MFS cash-out participate in the aggregate. Both fields are optional on those event types.

Optional translation requires both `NIGHT_WATCH_MODEL` and `OPENAI_API_KEY`. The local compiler handles recognized clauses and explicitly undefined measurements. For unresolved wording only, the service can send the enabled rule text and public catalog to the configured compatible endpoint (`NIGHT_WATCH_MODEL_BASE`, default OpenAI). The asynchronous call has a 1.25-second budget. Returned conditions are checked, and outcomes and stop flags are parsed locally. Accepted trees are journaled and evaluated deterministically. The judged configuration tested here leaves model settings unset.

## Credits and AI disclosure

RUET CSE Fest supplied the problem, rule language and Night 0 fixture. This work extends the participant’s AI-generated starting solution. OpenAI ChatGPT / Codex assisted with implementation, test design, verification and demo preparation. The earlier tool’s identity was not supplied. The server uses Python, Starlette, Uvicorn and SQLite. Python dependencies are pinned in `requirements.txt`. Docker provides packaging and the deployment example uses Caddy for TLS. The separate demo uses FFmpeg, Flite’s male RMS English voice and Pillow to display captured service responses.

[Festival rulebook](https://csefest.ruet.ac.bd/media/documents/2026-12/968f6c68-e94f-43de-a58d-06efd47c7ff7.pdf) · [Caddy HTTPS reverse proxy](https://caddyserver.com/docs/quick-starts/reverse-proxy/)
