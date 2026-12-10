"""Browser demo for the public decision API."""
HOME_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Night Watch · Risk operations</title>
<style>
:root{color-scheme:dark;--ink:#edf5ec;--muted:#aabbb3;--line:#354740;--lime:#c4f78c}
*{box-sizing:border-box}body{margin:0;background:#101916;color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif}main,header,footer{max-width:1020px;margin:auto;padding:0 22px}header,footer{display:flex;align-items:center;justify-content:space-between;gap:16px}header{padding-block:22px;border-bottom:1px solid var(--line)}header b{letter-spacing:-.04em;font-size:21px}header b{display:inline-flex;align-items:center;gap:10px}#night-watch-logo{display:block;border-radius:9px}a{color:var(--lime);text-underline-offset:4px}header a,footer{font-size:14px}.intro{padding:clamp(32px,6vw,72px) 0 26px}h1,h2,p{margin:0}h1{font-size:clamp(42px,7vw,80px);letter-spacing:-.065em;line-height:1.06}.intro p{margin-top:14px;color:var(--muted);max-width:56ch}.desk{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:stretch}.panel{background:#19251f;border:1px solid var(--line);border-radius:18px;padding:clamp(20px,4vw,34px);min-width:0}h2{font-size:22px;letter-spacing:-.04em}.balance{margin:18px 0 24px;color:var(--muted)}.balance strong{display:block;color:var(--ink);font-size:48px;line-height:1.2;letter-spacing:-.055em;font-variant-numeric:tabular-nums}label,.meta{color:var(--muted);font-size:14px}select,button{width:100%;border-radius:9px;padding:13px;font:inherit}select{margin:6px 0 12px;background:#101916;color:var(--ink);border:1px solid #65776b}button{background:var(--lime);color:#142215;font-weight:700;border:0;cursor:pointer}button:hover{background:#dafab7}button:disabled{opacity:.65;cursor:wait}:focus-visible{outline:3px solid #8cc8ff;outline-offset:3px}.receipt{background:#edf1df;color:#1a2820}.receipt .meta{color:#495b4a}.receipt h2{padding-bottom:16px;border-bottom:1px dashed #98a891}#decision{font-size:clamp(28px,5vw,44px);letter-spacing:-.055em;line-height:1.1;margin:24px 0 12px}#explain{margin-bottom:18px}details{border-top:1px dashed #98a891;padding-top:12px}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,monospace}footer{margin-top:32px;padding-block:20px;border-top:1px solid var(--line);color:var(--muted)}@media(max-width:650px){.desk{grid-template-columns:1fr}.intro{padding-top:32px}footer{align-items:flex-start;flex-wrap:wrap}}
input,textarea{display:block;width:100%;margin:6px 0 16px;background:#101916;color:var(--ink);border:1px solid #728177;border-radius:9px;padding:12px;font:inherit;box-sizing:border-box}textarea{resize:vertical}form{margin-top:18px}.hint{margin:-10px 0 18px;color:var(--muted);font-size:13px}#rows{list-style:none;margin:0;padding:0}#rows li{border-top:1px solid #bdc7b9;padding:10px 0}#rows small{display:block}#export{color:#193e29;display:inline-block;margin:12px 0;font-weight:650}#export[hidden]{display:none}#explain{overflow-wrap:anywhere}footer{justify-content:flex-end}#decision{font-size:clamp(25px,4vw,38px)}.receipt pre{max-height:320px;overflow:auto}header,main,footer{max-width:1180px}body{background:#101b1d;color:#edf4ec}.intro{padding:38px clamp(20px,4vw,46px);margin:24px 0 18px;background:linear-gradient(110deg,#23473f,#182f31);border:1px solid #48635c;border-radius:20px}.intro h1{font-size:clamp(38px,6vw,68px)}.panel{background:#1b2c2d}.receipt{background:#edf1df;color:#18291f}.desk{grid-template-columns:minmax(0,.92fr) minmax(0,1.08fr)}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:16px 0}.stat{padding:14px 18px;background:#213436;border-radius:12px;border:1px solid #425351}.stat span{display:block;color:#bacdc3;font-size:13px}.stat strong{font:600 clamp(20px,4vw,32px)/1.4 system-ui}.audit{margin-top:18px}.audit summary{color:#d1e6ce}.log{padding-left:20px}.log li{padding:5px}.actions{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.actions button{width:auto;font-size:14px;padding:8px 12px}.actions button:last-child{background:#ffddbe}.case{padding:14px 0;border-top:1px solid #a0b39f}.case p{font-size:14px}.receipt h3{margin:15px 0 6px}.evidence{font:13px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}.policy{margin:4px 0 16px;border-left:3px solid #a8cf8d;padding-left:12px;color:#c8d9cc;font-size:14px}nav{display:flex;gap:15px;font-size:14px}.receipt details{margin-top:15px}.audit pre{max-height:400px;overflow:auto}@media(max-width:700px){.desk{grid-template-columns:1fr}.stats{gap:5px}.stat{padding:9px}.stat span{font-size:12px}header{flex-wrap:wrap}nav{gap:8px}}.cabinet{margin:20px 0}.cabinet h3{margin:16px 0 6px}.cabinet-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:24px}.cabinet-list{display:grid;gap:8px;max-height:400px;overflow:auto}.cabinet-list button{background:#294440;color:#eff5eb;text-align:left;font-size:15px;border:1px solid #507069}.cabinet-list button[aria-pressed=true]{border-color:#b4e589}.cabinet-list small{display:block;color:#c6d7cb}.cabinet article{min-width:0;background:#142322;border-radius:12px;padding:18px}.cabinet p{color:#becdc3}.cabinet ol{padding-left:20px}.cabinet li{margin:8px 0}.savecase{margin-top:16px}.savecase textarea{margin-bottom:10px}.savecase button{width:auto}.cabinet select{margin:8px 0 14px}#save-state{margin:8px 0;font-size:14px}@media(max-width:700px){.cabinet-grid{grid-template-columns:1fr}}</style><link rel="icon" type="image/png" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAMAAADVRocKAAAAIGNIUk0AAHomAACAhAAA+gAAAIDoAAB1MAAA6mAAADqYAAAXcJy6UTwAAAA/UExURQExJSlSNgAiHm6QVbDOc1yBTeP8ik1zRt34h5OyZhlDL8HdeoKkXoCfWn6hXDpiPcfifaC9a0BkPwAfHD5nQZ5T/z8AAAAHdElNRQfqDAoPJRO2V0klAAAFm0lEQVRo3u1Z65abIBBWQES0Udu+/7MWZoZhEDDpbvqj54TT3Y0B5/LNnQ7DZ33WZ33WX6zxHxNT2ryLuhqMVvW3kzWj+gK5mtJo7NxkYN38Bg5qdrbDIGzob3NQOghqpzaDwGEZOiyUihs+LH5orsVGOlNPA2fXliHU4Ge9mNXBWs2iZ9+SRI0rUukyCD+VIdQwahP3iuWMHq88IvxIpGuDuGm34ns/GfgeV/oLZ83kC0KbTTRuGEQEs7+qcXNAXIgORywycT98PmossW5DNMf3HEJIMCm/EbkLPC7r4R4IFMLjkHlTgzlRzzBNeB5ec0TYusSA1LVuyvAkDVoBNRIJwsGM3iTpCf1MmBngCeMBHnyCP77lwcYKPEB2l/nZggBLwpZnu8CJZloLISgZuCynsLFz2QiCPrOnx3ZC8CyJtKQg1rIy7xVgNhFiFZwkIsGwhR4Fh9Ja3YxmLLuNhFfalNG7apF06VkgOZJwQ6GAY+PSZ3FCBjhGQr82qp3oZFuS31AIMd71yr6836R8NbocLpbhYrYFdFd4MMTcfVlU/rBOGlJYU1q+UEI82cM/KVk7mcG6QuSL+JUTZRM8a05WzkiOElN2WhkEhQ42vXLrQoDQAw8dtjB2HQeuVsEe4OX3ZX3E9z1VVsv2lfyu0pP4C7z9BKQTCG4qOKyxpevY4ncJT0yowTnVAp+XrgrqJ5o2iqAGLTOkMHYR52Qsp6HqjKjg3lXASAmUP0VUFdDLhBpZnOSbpMLZ63x2BAUxVLHIHZazU86X9oL/EcsX0tzxeMcK6pT8NUSkvtAVPpvyiI6vjrqBQeVCoqWJ2kRcY6tgBVlXeG80bpAD7AXAY+fQqQdQDkJnhw9b+HjM8ePsSr8RFSJ0H3DiyFIfN7Gwyj0s4maM6C4c2UW1p0Z2xN7A5Ei1zXCWPgrlEwRFxSEoRPgSOpiXd+qnfA7V8F6jL0IXMyoxEMU1gHzpv2KnTy+WR8nMWwOjI5s4v5Ucjo3thHFbDKB/C65bK4CNHdv/sKJDAz+fpMdOQ/J9pBi+yvzi48+rCtc8gl0YWit0/UFg5RfOa14FlUgJeTITqjFC/zqMAx48LcQ2eYoUQlRQZIfI/RU9H5rSXxMVDvS+xdEksV4V2BlhkzWNS5Mb2nUOmIQWN3bT80pN6agTbp4UT05wyXjRf1O/4znssk2TjGqPDqh0ao6YHirgOSirWDvz2ZlDTVScMkdC2pKbRroQfHdebTBOJ1XjZGiTS7Kraq2R5c2uXhg4/Dt1oyaEyfQsm/tT5IblenwR6S8xp5A4h84snCZZhm9ONjO/wbV4ARy8Oaf3NSaUqVszd4oZjt8A3GN7TPQ88+LNZZvyMOupZtxU/QMTl7BnEjiubBJfb6LlIWn06StDfXQznyMC1t1swwHTb4wIxC6MrlSgMuCNdHRoTqNk8xSNQL291Dzete+eh1VuRWoVGgqAhyf9hrtlrim5hrBWAFN5SgS33S+mpNQrHrq6s3GVhCGNTyvP1eHv4675DUYQxTfe2UzFnU1EulQAMky+5Qg/dyYYoAUR7XNU+jDy4sE5KU7s84vJl1qdOx2Gh732QeJqQz1+5M9zOTfED49BDc+WShWGe+rmJWKGM3feL9+LznwVkobXmgPQF1cbqc17aRFOudWqh99QYzlkUOHtBXQqnMSYXXLAkT1p+DfoCAgOHh6rAV6laZfuwp76ThsnnTEoR3iVLjUo5l/xnTZOZxLfSQ6JPkXW+Y07dUUNENkBKRF98tD1exfqGad8TzCK21kaL7/FAlrSxCFk6vHIiWR5dvXxGgucP7B39XAdQ4G7v4M8rJmv2ozhW6n52+gIJTgF8rj2VdfssqAU+OXAfYEFuCzOT+/4v54WTjrN9v+E/kAu+x7X7LLY3+ean/VZn/X/rD89mF1ftwnSGQAAACV0RVh0ZGF0ZTpjcmVhdGUAMjAyNi0xMi0xMFQxNTozNzowNyswMDowMNah2xUAAAAldEVYdGRhdGU6bW9kaWZ5ADIwMjYtMTItMTBUMTU6Mzc6MDcrMDA6MDCn/GOpAAAAKHRFWHRkYXRlOnRpbWVzdGFtcAAyMDI2LTEyLTEwVDE1OjM3OjE4KzAwOjAwygsyAQAAAABJRU5ErkJggg=="></head><body><header><b><img id="night-watch-logo" width="40" height="40" alt="" src="data:image/png;base64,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">Night Watch</b><nav><a href="#queue">Review queue</a><a href="#cabinet">Casebook</a><a href="#audit">Audit trail</a><a href="/health">API health</a></nav></header><main>
<section class="intro"><h1>Payment risk operations</h1><p>Investigate a fictional payment from the first risk signal to the analyst’s final decision. Every case runs against the live Night Watch API.</p></section>
<div class="stats" aria-label="Current case totals"><div class="stat"><span>Payments processed</span><strong id="count">0</strong></div><div class="stat"><span>Awaiting review</span><strong id="pending">0</strong></div><div class="stat"><span>Available balance</span><strong id="available">—</strong></div></div>
<div class="desk"><section class="panel"><h2>Case setup</h2><form id="form">
<label for="signal">Case type</label><select id="signal"><option value="review">Analyst review · large transfer</option><option value="recent">Account takeover · recent SIM swap</option><option value="none">Routine payments · balance check</option></select>
<p id="policy" class="policy"></p><label for="balance">Opening balance (BDT)</label><input id="balance" type="number" min="0" max="999999999" step="1" value="8000" required>
<label for="amounts">Transfers in order (BDT)</label><textarea id="amounts" rows="2" required>5000, 1000</textarea><p class="hint">Enter up to 10 whole-taka amounts, separated by commas or new lines.</p><button id="run">Run scenario</button></form></section>
<section class="panel receipt"><h2>Decision ledger</h2><div role="status"><h3 id="decision">Awaiting case</h3><p id="explain">Run the scenario to inspect each transfer and the rule behind it.</p></div><ol id="rows"></ol>
<h3 id="queue">Analyst review queue</h3><p id="empty">No payments awaiting review.</p><div id="cases"></div></section></div>
<section class="panel audit" id="audit"><h2>Case audit trail</h2><ol id="log" class="log"></ol><a id="export" style="color:#c4f78c" hidden download="night-watch-case.json">Download case file (JSON)</a><details id="details" hidden><summary>Inspect API exchanges</summary><pre id="raw"></pre></details>
<div class="savecase" id="handoff" hidden><h3>Shift handoff</h3><label for="note">Analyst note (optional)</label><textarea id="note" rows="2" maxlength="600" placeholder="What happened, and what should the next analyst check?"></textarea><button id="savecase">Save case snapshot</button><p id="save-state" role="status"></p></div></section>
<section class="panel cabinet" id="cabinet"><h2>Casebook</h2><p>Read saved snapshots on this browser. Each snapshot records the case as it stood when saved.</p><div class="cabinet-grid"><div><h3>Case inbox</h3><label for="filter">Review status</label><select id="filter"><option value="all">All saved cases</option><option value="open">Awaiting analyst review</option><option value="clear">No pending reviews</option></select><div class="cabinet-list" id="inbox"></div></div><article aria-live="polite"><h3 id="case-title">Case details</h3><p id="case-summary">Select a saved case to inspect its timeline.</p><p id="case-note"></p><ol id="case-events"></ol></article></div></section></main>
<footer><a href="https://github.com/404Ah-Nafis/byte-city-night-watch">GitHub repository</a></footer>
<script>
const $ = id => document.getElementById(id);
const taka = value => '৳' + value.toLocaleString('en-BD');
const ts = '2026-01-01T00:00:00+06:00';
const customer = {id:'demo-user',segment:'GENERAL',age_band:'26-35',account_age_days:1,last_active_days:0,avg_monthly_out:0,home_geo:'Demo'};

function buildEvents(balance, amounts, signal) {
  const session_id = signal === 'review' ? 'analyst-' + crypto.randomUUID() : ['public-sim-policy-v1', signal, balance, ...amounts].join('-');
  const base = {session_id, ts, received_at:ts};
  const start = {...base,seq:1,type:'SESSION_START',config:{night_start:ts,night_end:'2026-01-01T03:00:00+06:00',
    gap_timeout_ms:1000,hold_capacity_per_hour:signal === 'review' ? 10 : 1,accounts:[{account_id:'demo-wallet',customer_id:customer.id,balance}],
    rules:{version:'demo',default:{decision:'APPROVE',reason:'NONE'},rules:signal === 'review' ? [{id:'LARGE-TRANSFER-REVIEW',priority:1,enabled:true,text:"If the amount is 5000 Taka or more, then hold it with no fraud reason, and don't check any further rules."}] : [{id:'RECENT-SIM-NEW-PAYEE',priority:1,enabled:true,text:"If the customer's SIM was swapped 30 minutes ago or less and it is a transfer to a payee they have never paid before, then decline it as an account takeover, freeze the account, and don't check any further rules."}]}}};
  const signals = signal === 'recent' ? [{...base,seq:2,type:'SIM_SWAP',customer}] : [];
  return [start, ...signals, ...amounts.map((amount,i) => ({...base,ts:'2026-01-01T00:10:00+06:00',received_at:'2026-01-01T00:10:00+06:00',seq:i+2+signals.length,type:'TRANSFER',account_id:'demo-wallet',customer,amount,
    rail:'NPSB',device_id:'demo-device',geo:'Demo',counterparty:{account_id:'demo-payee',bank:'Demo',name:'Example',first_seen:null}}))];
}


const policies = {
  review:'Reserve transfers of ৳5,000 or more for review. Confirm a legitimate payment or refund a fraudulent one.',
  recent:'A reported SIM replacement ten minutes before a transfer to a new payee triggers the account-takeover rule.',
  none:'Run the same new-payee payments without a reported SIM replacement. Available funds and prior payments still matter.'
};
function policy(){ $('policy').textContent = policies[$('signal').value]; }
$('signal').onchange = policy;
policy();
let receipt, nextSeq, available, fileUrl, busy, held;
const reviews = new Map();
function lock(value){
  busy=value;
  for(const id of ['run','signal','amounts','balance','savecase']) $(id).disabled=value;
  for(const button of $('cases').querySelectorAll('button')) button.disabled=value || (!!held && button!==held);
}
function publish(){
  $('available').textContent=taka(available);
  $('count').textContent=$('rows').children.length;
  $('pending').textContent=reviews.size;
  $('empty').hidden=reviews.size>0;
  $('handoff').hidden=false;
  receipt.available_balance=available;
  receipt.open_reviews=[...reviews.keys()];
  receipt.analyst_note=$('note').value.trim();
  const json=JSON.stringify(receipt,null,2);
  $('raw').textContent=json; $('details').hidden=false;
  if(fileUrl) URL.revokeObjectURL(fileUrl);
  fileUrl=URL.createObjectURL(new Blob([json],{type:'application/json'}));
  $('export').href=fileUrl; $('export').hidden=false;
}
async function send(event){
  const response=await fetch('/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(event)});
  const text=await response.text();
  let answer;
  try {answer=JSON.parse(text);} catch {answer=null;}
  receipt.exchanges.push({request:event,status:response.status,response:answer??text});
  if(!response.ok || !answer?.decision) throw new Error(event.type+' · HTTP '+response.status+' '+(answer?.error||''));
  const li=document.createElement('li');
  li.textContent='#'+event.seq+'  '+event.type+' → '+answer.decision+(event.verdict?' · '+event.verdict+' for transfer #'+event.ref_seq:'');
  $('log').append(li);
  return answer;
}
function queue(event){
  const box=document.createElement('div'); box.className='case';
  const title=document.createElement('strong'); title.textContent='Transfer #'+event.seq+' · '+taka(event.amount);
  const note=document.createElement('p'); note.textContent='Funds reserved. Record an analyst decision.';
  const actions=document.createElement('div');actions.className='actions';
  const entry={box,actions,note}; reviews.set(event.seq,entry);
  for(const [value,label] of [['LEGIT','Confirm legitimate'],['FRAUD','Mark fraud & refund']]){
    const b=document.createElement('button'); b.value=value;b.textContent=label;b.disabled=busy;
    b.onclick=async()=>{
      if(busy || (held && held!==b))return;
      held=b; lock(true);
      try{
        await send({session_id:event.session_id,seq:nextSeq,ts:event.ts,received_at:event.ts,type:'ANALYST_VERDICT',ref_seq:event.seq,verdict:value});
        nextSeq++; if(value==='FRAUD')available+=event.amount;
        reviews.delete(event.seq); actions.remove(); held=null;
        note.textContent=value==='FRAUD'?'Fraud confirmed · '+taka(event.amount)+' restored.':'Legitimate payment confirmed · reserved funds settled.';
      }catch(err){note.textContent=err.message+'. Retry this verdict.';}
      finally{lock(false);publish();}
    };
    actions.append(b);
  }
  box.append(title,note,actions);$('cases').append(box);
}
$('amounts').oninput=()=>$('amounts').setCustomValidity('');
$('form').onsubmit=async e=>{
  e.preventDefault(); if(busy)return;
  const parts=$('amounts').value.trim().split(/[,\n]/).map(s=>s.trim());
  if(parts.length>10||parts.some(x=>!/^\d{1,9}$/.test(x)||Number(x)<1)){
    $('amounts').setCustomValidity('Enter 1–10 positive whole amounts of up to nine digits.');$('amounts').reportValidity();return;
  }
  const signal=$('signal').value, opening=$('balance').valueAsNumber;
  const events=buildEvents(opening,parts.map(Number),signal);
  receipt={case_id:crypto.randomUUID(),case_type:signal,session_id:events[0].session_id,opening_balance:opening,exchanges:[]};
  $('note').value=''; $('save-state').textContent='';
  available=opening; nextSeq=events.length+1;held=null;reviews.clear();
  lock(true);for(const id of ['log','rows','cases'])$(id).replaceChildren();$('details').open=false;
  $('decision').textContent='Processing…';$('explain').textContent='Submitting events to /decide.';publish();
  try{
    for(const event of events){
      const answer=await send(event);
      if(event.type!=='TRANSFER')continue;
      available=answer.balance_after;
      const li=document.createElement('li'),small=document.createElement('small');
      li.textContent=taka(event.amount)+' · '+answer.decision;
      small.textContent=[...answer.matched_rules,...answer.reason_codes.filter(x=>x!=='NONE'),'Available '+taka(available)].join(' · ');
      li.append(small);$('rows').append(li);
      if(answer.decision==='HOLD')queue(event);
      publish();
    }
    $('decision').textContent='Payments processed';$('explain').textContent=reviews.size?'Inspect the held payments below and record a verdict.':'All transfer decisions are recorded below.';
  }catch(err){$('decision').textContent='Scenario interrupted';$('explain').textContent=err.message;for(const x of reviews.values())x.actions.remove();}
  finally{lock(false);publish();}
};

const prefix='night-watch:casebook:v1:';
const names={review:'Large transfer review',recent:'SIM swap investigation',none:'Routine payment check'};
let selectedCase='';
function getCases(){
  const saved=[];
  for(const key of Object.keys(localStorage)){
    if(!key.startsWith(prefix))continue;
    try{
      const entry=JSON.parse(localStorage.getItem(key));
      if(entry?.case_id && Array.isArray(entry.exchanges) && Array.isArray(entry.open_reviews))saved.push(entry);
    }catch{/* Skip unreadable snapshots. */}
  }
  return saved.sort((a,b)=>b.saved_at.localeCompare(a.saved_at));
}
function renderCases(){
  const list=$('inbox');list.replaceChildren();$('case-events').replaceChildren();$('case-note').textContent='';
  $('case-title').textContent='Case details';$('case-summary').textContent='Select a saved case to inspect its timeline.';
  let saved;
  try{saved=getCases();}catch{list.textContent='Browser storage is unavailable. You can still download the JSON case file.';return;}
  const filter=$('filter').value;
  const matches=saved.filter(c=>filter==='all'||(filter==='open')===Boolean(c.open_reviews.length));
  if(!matches.length){list.textContent=saved.length?'No cases match this filter.':'Your saved cases will appear here.';return;}
  const c=matches.find(x=>x.case_id===selectedCase)||matches[0];selectedCase=c.case_id;
  for(const row of matches){
    const button=document.createElement('button'),meta=document.createElement('small');
    button.type='button';button.textContent=names[row.case_type]+' · '+row.case_id.slice(0,8);
    meta.textContent=new Date(row.saved_at).toLocaleString()+' · '+row.open_reviews.length+' pending';
    button.append(meta);button.setAttribute('aria-pressed',String(row.case_id===selectedCase));
    button.onclick=()=>{selectedCase=row.case_id;renderCases();};list.append(button);
  }
  $('case-title').textContent=names[c.case_type]+' · '+c.case_id.slice(0,8);
  $('case-summary').textContent='Opening '+taka(c.opening_balance)+' → available '+taka(c.available_balance)+' · '+c.open_reviews.length+' pending review';
  $('case-note').textContent=c.analyst_note?'Analyst note: '+c.analyst_note:'No analyst note saved.';
  for(const x of c.exchanges){
    const li=document.createElement('li'),e=x.request;
    li.textContent='#'+e.seq+' '+e.type+(e.amount?' '+taka(e.amount):'')+' → '+(x.response?.decision || 'HTTP '+x.status)+(e.verdict?' · '+e.verdict+' on transfer #'+e.ref_seq:'');
    $('case-events').append(li);
  }
}
$('note').oninput=()=>{if(receipt)publish();$('save-state').textContent='Note edited. Save to update the casebook.';};
$('savecase').onclick=()=>{
  if(busy||!receipt)return;
  const snapshot={...receipt,saved_at:new Date().toISOString(),analyst_note:$('note').value.trim()};
  try{
    localStorage.setItem(prefix+receipt.case_id,JSON.stringify(snapshot));
    selectedCase=receipt.case_id;$('filter').value='all';renderCases();
    $('save-state').textContent='Snapshot saved in this browser’s casebook.';
  }catch{$('save-state').textContent='Browser storage is unavailable or full. Download the JSON case file instead.';}
};
$('filter').onchange=renderCases;
window.addEventListener('storage', e=>{if(!e.key||e.key.startsWith(prefix))renderCases();});
renderCases();
</script></body></html>"""
