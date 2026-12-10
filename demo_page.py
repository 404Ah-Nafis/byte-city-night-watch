"""Browser demo for the public decision API."""
HOME_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Night Watch · Transfer desk</title>
<style>
:root{color-scheme:dark;--ink:#edf5ec;--muted:#aabbb3;--line:#354740;--lime:#c4f78c}
*{box-sizing:border-box}body{margin:0;background:#101916;color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif}main,header,footer{max-width:1020px;margin:auto;padding:0 22px}header,footer{display:flex;align-items:center;justify-content:space-between;gap:16px}header{padding-block:22px;border-bottom:1px solid var(--line)}header b{letter-spacing:-.04em;font-size:21px}header b::before{content:"◐";color:var(--lime);margin-right:8px}a{color:var(--lime);text-underline-offset:4px}header a,footer{font-size:14px}.intro{padding:clamp(32px,6vw,72px) 0 26px}h1,h2,p{margin:0}h1{font-size:clamp(42px,7vw,80px);letter-spacing:-.065em;line-height:1.06}.intro p{margin-top:14px;color:var(--muted);max-width:56ch}.desk{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:stretch}.panel{background:#19251f;border:1px solid var(--line);border-radius:18px;padding:clamp(20px,4vw,34px);min-width:0}h2{font-size:22px;letter-spacing:-.04em}.balance{margin:18px 0 24px;color:var(--muted)}.balance strong{display:block;color:var(--ink);font-size:48px;line-height:1.2;letter-spacing:-.055em;font-variant-numeric:tabular-nums}label,.meta{color:var(--muted);font-size:14px}select,button{width:100%;border-radius:9px;padding:13px;font:inherit}select{margin:6px 0 12px;background:#101916;color:var(--ink);border:1px solid #65776b}button{background:var(--lime);color:#142215;font-weight:700;border:0;cursor:pointer}button:hover{background:#dafab7}button:disabled{opacity:.65;cursor:wait}:focus-visible{outline:3px solid #8cc8ff;outline-offset:3px}.receipt{background:#edf1df;color:#1a2820}.receipt .meta{color:#495b4a}.receipt h2{padding-bottom:16px;border-bottom:1px dashed #98a891}#decision{font-size:clamp(28px,5vw,44px);letter-spacing:-.055em;line-height:1.1;margin:24px 0 12px}#explain{margin-bottom:18px}details{border-top:1px dashed #98a891;padding-top:12px}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,monospace}footer{margin-top:32px;padding-block:20px;border-top:1px solid var(--line);color:var(--muted)}@media(max-width:650px){.desk{grid-template-columns:1fr}.intro{padding-top:32px}footer{align-items:flex-start;flex-wrap:wrap}}
</style></head><body><header><b>Night Watch</b><a href="/health">API health</a></header><main>
<section class="intro"><h1>Transfer desk</h1><p>Send a fictional transfer and inspect the banking API’s decision, reason codes and remaining balance.</p></section>
<div class="desk"><section class="panel"><h2>Demo account</h2><p class="balance">Opening balance<strong>৳100</strong></p>
<label for="amount">Transfer amount</label><select id="amount"><option value="150">৳150 · Above balance</option><option value="60">৳60 · Within balance</option></select><button id="run">Run demo transfer</button></section>
<section class="panel receipt" aria-labelledby="receipt"><h2 id="receipt">Decision receipt</h2><div aria-live="polite"><h3 id="decision">Awaiting transfer</h3><p id="explain">Choose an amount and run the demo to receive a decision.</p></div>
<details id="details" hidden><summary>View API response</summary><pre id="raw"></pre></details></section></div></main>
<footer><span>RUET CSE Fest 2K27 · Byte City AI Hackathon</span><a href="https://github.com/404Ah-Nafis/byte-city-night-watch">GitHub repository</a></footer>
<script>
const ts = '2026-01-01T00:00:00+06:00';
const demo = {session_id:'public-demo-synthetic-01',ts,received_at:ts};
const customer = {id:'demo-user',segment:'GENERAL',age_band:'26-35',account_age_days:1,last_active_days:0,avg_monthly_out:0,home_geo:'Demo'};
function buildEvents(amount) {
  const session = {...demo,session_id:'public-demo-transfer-v2-' + amount};
  return [
  {...session,seq:1,type:'SESSION_START',config:{night_start:ts,night_end:'2026-01-01T03:00:00+06:00',gap_timeout_ms:1000,hold_capacity_per_hour:1,accounts:[{account_id:'demo-wallet',customer_id:customer.id,balance:100}],rules:{version:'demo',default:{decision:'APPROVE',reason:'NONE'},rules:[]}}},
  {...session,seq:2,type:'TRANSFER',account_id:'demo-wallet',customer,amount,rail:'NPSB',device_id:'demo-device',geo:'Demo',counterparty:{account_id:'demo-payee',bank:'Demo',name:'Example',first_seen:null}}
];
}

const run = document.querySelector('#run');
const amount = document.querySelector('#amount');
const decision = document.querySelector('#decision');
const explanation = document.querySelector('#explain');
const details = document.querySelector('#details');
run.onclick = async () => {
  run.disabled = amount.disabled = true;
  details.hidden = true;
  details.open = false;
  decision.textContent = 'Processing…';
  explanation.textContent = 'Sending demo events to /decide.';
  try {
    for (const event of buildEvents(Number(amount.value))) {
      const response = await fetch('/decide', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(event)});
      if (!response.ok) throw new Error(event.type + ' returned HTTP ' + response.status);
      const answer = await response.json();
      if (event.type === 'TRANSFER') {
        decision.textContent = answer.decision;
        explanation.textContent = answer.explanation + ' Balance after transfer: ৳' + answer.balance_after + '.';
        document.querySelector('#raw').textContent = JSON.stringify(answer,null,2);
        details.hidden = false;
      }
    }
  } catch (error) {
    decision.textContent = 'Request failed';
    explanation.textContent = error.message;
  } finally {
    run.disabled = amount.disabled = false;
  }
};
</script></body></html>"""
