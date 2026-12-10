"""Browser demo for the public decision API."""
HOME_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Night Watch · Transfer desk</title>
<style>
:root{color-scheme:dark;--ink:#edf5ec;--muted:#aabbb3;--line:#354740;--lime:#c4f78c}
*{box-sizing:border-box}body{margin:0;background:#101916;color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif}main,header,footer{max-width:1020px;margin:auto;padding:0 22px}header,footer{display:flex;align-items:center;justify-content:space-between;gap:16px}header{padding-block:22px;border-bottom:1px solid var(--line)}header b{letter-spacing:-.04em;font-size:21px}header b::before{content:"◐";color:var(--lime);margin-right:8px}a{color:var(--lime);text-underline-offset:4px}header a,footer{font-size:14px}.intro{padding:clamp(32px,6vw,72px) 0 26px}h1,h2,p{margin:0}h1{font-size:clamp(42px,7vw,80px);letter-spacing:-.065em;line-height:1.06}.intro p{margin-top:14px;color:var(--muted);max-width:56ch}.desk{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:stretch}.panel{background:#19251f;border:1px solid var(--line);border-radius:18px;padding:clamp(20px,4vw,34px);min-width:0}h2{font-size:22px;letter-spacing:-.04em}.balance{margin:18px 0 24px;color:var(--muted)}.balance strong{display:block;color:var(--ink);font-size:48px;line-height:1.2;letter-spacing:-.055em;font-variant-numeric:tabular-nums}label,.meta{color:var(--muted);font-size:14px}select,button{width:100%;border-radius:9px;padding:13px;font:inherit}select{margin:6px 0 12px;background:#101916;color:var(--ink);border:1px solid #65776b}button{background:var(--lime);color:#142215;font-weight:700;border:0;cursor:pointer}button:hover{background:#dafab7}button:disabled{opacity:.65;cursor:wait}:focus-visible{outline:3px solid #8cc8ff;outline-offset:3px}.receipt{background:#edf1df;color:#1a2820}.receipt .meta{color:#495b4a}.receipt h2{padding-bottom:16px;border-bottom:1px dashed #98a891}#decision{font-size:clamp(28px,5vw,44px);letter-spacing:-.055em;line-height:1.1;margin:24px 0 12px}#explain{margin-bottom:18px}details{border-top:1px dashed #98a891;padding-top:12px}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,monospace}footer{margin-top:32px;padding-block:20px;border-top:1px solid var(--line);color:var(--muted)}@media(max-width:650px){.desk{grid-template-columns:1fr}.intro{padding-top:32px}footer{align-items:flex-start;flex-wrap:wrap}}
input,textarea{display:block;width:100%;margin:6px 0 16px;background:#101916;color:var(--ink);border:1px solid #728177;border-radius:9px;padding:12px;font:inherit;box-sizing:border-box}textarea{resize:vertical}form{margin-top:18px}.hint{margin:-10px 0 18px;color:var(--muted);font-size:13px}#rows{list-style:none;margin:0;padding:0}#rows li{border-top:1px solid #bdc7b9;padding:10px 0}#rows small{display:block}#export{color:#193e29;display:inline-block;margin:12px 0;font-weight:650}#export[hidden]{display:none}#explain{overflow-wrap:anywhere}footer{justify-content:flex-end}#decision{font-size:clamp(25px,4vw,38px)}.receipt pre{max-height:320px;overflow:auto}</style></head><body><header><b>Night Watch</b><a href="/health">API health</a></header><main>
<section class="intro"><h1>Transfer desk</h1><p>Test a transfer to a new payee. Compare the same payment before and after a reported SIM replacement, using a fictional account and the live decision API.</p></section>
<div class="desk"><section class="panel"><h2>Payment scenario</h2><form id="form">
<label for="signal">Account activity before payment</label><select id="signal"><option value="recent">SIM replaced 10 minutes ago</option><option value="none">No SIM replacement reported</option></select><p class="hint" style="margin-top:2px">Demo policy: decline a transfer to a new payee within 30 minutes of a SIM replacement and freeze outgoing payments.</p>
<label for="balance">Opening balance (BDT)</label><input id="balance" type="number" min="0" max="999999999" step="1" value="8000" required>
<label for="amounts">Transfers in order (BDT)</label><textarea id="amounts" rows="2" required aria-describedby="hint">5000</textarea>
<p id="hint" class="hint">Enter up to 10 whole-taka amounts, separated by commas or new lines.</p><button id="run">Run scenario</button></form></section>
<section class="panel receipt" aria-labelledby="receipt"><h2 id="receipt">Decision receipt</h2><div role="status"><h3 id="decision">Awaiting scenario</h3><p id="explain">Your opening balance and transfer decisions will appear here.</p></div>
<ol id="rows"></ol><a id="export" hidden download="night-watch-receipt.json">Download JSON receipt</a><details id="details" hidden><summary>Inspect requests and responses</summary><pre id="raw"></pre></details></section></div></main>
<footer><a href="https://github.com/404Ah-Nafis/byte-city-night-watch">GitHub repository</a></footer>
<script>
const $ = id => document.getElementById(id);
const taka = value => '৳' + value.toLocaleString('en-BD');
const ts = '2026-01-01T00:00:00+06:00';
const customer = {id:'demo-user',segment:'GENERAL',age_band:'26-35',account_age_days:1,last_active_days:0,avg_monthly_out:0,home_geo:'Demo'};

function buildEvents(balance, amounts, signal) {
  const session_id = ['public-sim-policy-v1', signal, balance, ...amounts].join('-');
  const base = {session_id, ts, received_at:ts};
  const start = {...base,seq:1,type:'SESSION_START',config:{night_start:ts,night_end:'2026-01-01T03:00:00+06:00',
    gap_timeout_ms:1000,hold_capacity_per_hour:1,accounts:[{account_id:'demo-wallet',customer_id:customer.id,balance}],
    rules:{version:'demo',default:{decision:'APPROVE',reason:'NONE'},rules:[{id:'RECENT-SIM-NEW-PAYEE',priority:1,enabled:true,text:"If the customer's SIM was swapped 30 minutes ago or less and it is a transfer to a payee they have never paid before, then decline it as an account takeover, freeze the account, and don't check any further rules."}]}}};
  const signals = signal === 'recent' ? [{...base,seq:2,type:'SIM_SWAP',customer}] : [];
  return [start, ...signals, ...amounts.map((amount,i) => ({...base,ts:'2026-01-01T00:10:00+06:00',received_at:'2026-01-01T00:10:00+06:00',seq:i+2+signals.length,type:'TRANSFER',account_id:'demo-wallet',customer,amount,
    rail:'NPSB',device_id:'demo-device',geo:'Demo',counterparty:{account_id:'demo-payee',bank:'Demo',name:'Example',first_seen:null}}))];
}

let fileUrl;
function showReceipt(receipt) {
  const json = JSON.stringify(receipt,null,2);
  $('raw').textContent = json;
  $('details').hidden = false;
  if (fileUrl) URL.revokeObjectURL(fileUrl);
  fileUrl = URL.createObjectURL(new Blob([json],{type:'application/json'}));
  $('export').href = fileUrl;
  $('export').hidden = false;
}

$('amounts').oninput = () => $('amounts').setCustomValidity('');
$('form').onsubmit = async e => {
  e.preventDefault();
  const parts = $('amounts').value.trim().split(/[,\n]/).map(x=>x.trim());
  if (parts.length > 10 || parts.some(x=>!/^\d{1,9}$/.test(x) || Number(x)<1)) {
    $('amounts').setCustomValidity('Enter 1–10 amounts, each between 1 and 999999999 taka.');
    $('amounts').reportValidity();
    return;
  }
  const amounts = parts.map(Number);
  const opening = $('balance').valueAsNumber;
  const signal = $('signal').value;
  const receipt = {signal,opening_balance:opening, transfers:amounts, exchanges:[]};
  $('run').disabled = $('signal').disabled = $('amounts').disabled = $('balance').disabled = true;
  $('rows').replaceChildren();
  $('details').open = false;
  $('details').hidden = $('export').hidden = true;
  $('decision').textContent = 'Processing…';
  $('explain').textContent = 'Opening the session.';
  let remaining = opening;
  try {
    for (const event of buildEvents(opening,amounts,signal)) {
      const response = await fetch('/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(event)});
      const text = await response.text();
      let answer;
      try { answer = JSON.parse(text); } catch { answer = null; }
      receipt.exchanges.push({request:event,status:response.status,response:answer ?? text});
      if (!response.ok || !answer) throw new Error(event.type + ' returned HTTP ' + response.status + (answer?.error ? ' · ' + answer.error : ''));
      if (event.type === 'TRANSFER') {
        remaining = answer.balance_after;
        const item = document.createElement('li');
        const reason = document.createElement('small');
        item.textContent = ($('rows').children.length+1) + '. ' + taka(event.amount) + ' · ' + answer.decision;
        reason.textContent = answer.reason_codes.join(', ') + ' · Balance ' + taka(remaining);
        if (answer.actions.some(action => action.type === 'FREEZE')) {
          reason.textContent += ' · Outgoing payments frozen by the demo policy';
        }
        item.append(reason); $('rows').append(item);
      }
    }
    $('decision').textContent = taka(remaining) + ' remaining';
    $('explain').textContent = 'Opening balance ' + taka(opening) + ' · ' + amounts.length + (amounts.length===1 ? ' transfer processed' : ' transfers processed');
  } catch (err) {
    receipt.error = err.message;
    $('decision').textContent = 'Scenario interrupted';
    $('explain').textContent = err.message + '. Run the same scenario to retry.';
  } finally {
    showReceipt(receipt);
    $('run').disabled = $('signal').disabled = $('amounts').disabled = $('balance').disabled = false;
  }
};
</script></body></html>"""
