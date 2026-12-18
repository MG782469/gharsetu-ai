/* GharSetu worker dashboard: live view of every case, demo fault buttons, assisted mode. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const inr = (n) => (n == null ? '—' : (n < 0 ? '-₹' : '₹') + Math.abs(n).toLocaleString('en-IN'));
  const EVENT_HI = { CASE_OPENED: 'Case khula', CONSENT: 'Sahmati mili', FACTS_UPDATED: 'Jaankari update', DOCUMENT_ADDED: 'Document mila',
    BLOCKER_RAISED: 'Rukawat mili', REPLANNED: 'Plan dobara bana', SCREENED: 'Yojana jaanch', SCHEME_CHOSEN: 'Yojana chuni',
    COST_PLANNED: 'Kharcha nikala', FUNDING_PLANNED: 'Paise ka plan', FUNDING_CHOSEN: 'Funding option chuna', APPROVED: 'Haan mili',
    APPROVALS_VOIDED: 'Purani Haan radd (case badla)', PHOTO_FLAGGED: 'Photo par sawaal (dekhna hoga)', PHOTO_ACCEPTED: 'Photo worker ne maani', ACTION_SIMULATED: 'Kaam hua (SIMULATED)', FAULT_INJECTED: 'Demo: rukawat daali',
    FOLLOWUP_SENT: 'Yaad dilaaya', TIME_SKIP: 'Demo: samay aage', LLM_FALLBACK: 'AI fallback (rules se jawab)', ASSISTED_MODE: 'Assisted mode (worker)',
    INSTALMENT_REPORTED: 'Kisht ki khabar (family)', ROLE_ACTION: 'Role phone ka kaam', PASSPORT_SIGNED: 'Passport sign hua', LOAN_SANCTIONED: 'SHG loan manzoor (simulated)' };
  const SCHEME_HI = { POTENTIAL_MATCH: 'Sambhavit match', UNVERIFIED: 'Jaankari adhoori', LIKELY_EXCLUDED: 'Shayad bahar' };
  const DOC_HI = { aadhaar: 'Aadhaar', land_record: 'Zameen ka kagaz', bank_passbook: 'Bank passbook', stage_photo: 'Stage photo' };
  const OWNER_HI = { family: 'Parivaar', panchayat: 'Panchayat', circle_office: 'Circle office', janai_cafe: 'JanAI Café', mason: 'Mistri', agent: 'GharSetu' };
  const STATUS_BADGE = { done: 'b-ok', blocked: 'b-bad', paused: 'b-mut', todo: 'b-todo', in_progress: 'b-todo' };
  let asking = false, locked = false;
  function showLocked() {
    $('main').innerHTML = '<div class="card empty">🔒 Ye dashboard JanAI Café worker ke liye hai. <button id="unlock">Token daalein</button></div>';
  }
  const NEEDS_NEW_DOC = ['DOCUMENT_MISMATCH', 'OWNER_NOT_APPLICANT'];
  let lastSig = '', selected = new URLSearchParams(location.search).get('case') || localStorage.getItem('gs_sel'), token = localStorage.getItem('gs_wtoken') || '', assisted = false, lastVersion = null, lastTop = null;

  async function api(path, opts) {
    opts = opts || {};
    const h = Object.assign({ 'Content-Type': 'application/json' }, token ? { 'X-Worker-Token': token } : {});
    const r = await fetch(path, Object.assign({}, opts, { headers: h }));
    if (r.status === 401) {
      if (asking || locked) throw new Error('worker token chahiye');
      asking = true;
      const t = prompt('Worker token (JanAI Café):');
      asking = false;
      if (!t) { locked = true; showLocked(); throw new Error('worker token chahiye'); }
      token = t; localStorage.setItem('gs_wtoken', token);
      return api(path, opts);
    }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || r.statusText);
    return j;
  }
  function toast(t) { const d = document.createElement('div'); d.className = 'toast'; d.textContent = t; document.body.appendChild(d); setTimeout(() => d.remove(), 4500); }

  async function loadImpact() {
    const m = await api('/api/impact');
    const tiles = [['cases', 'Cases'], ['blockers_caught', 'Rukawatein pakdi'], ['cases_ready', 'Paise ka plan taiyaar'], ['avg_days_blocked', 'Ausat din ruke'],
      ['actions_approved', 'Family ki Haan'], ['actions_simulated', 'Simulated kaam'], ['followups_sent', 'Follow-ups bheje']];
    $('tiles').innerHTML = tiles.map(([k, l]) => `<div class="tile"><b>${esc(m[k])}</b><span>${l}</span></div>`).join('')
      + `<div class="lbl">Impact panel — ${esc(m.label)} (sirf is demo ke cases)</div>`;
  }

  async function loadCases() {
    const { cases: all } = await api('/api/cases');
    const cases = all.filter((c) => c.consent).concat(all.filter((c) => !c.consent));  // consented cases first
    $('count').textContent = cases.length;
    if (selected && !cases.some(c => c.id === selected)) {
      selected = null; assisted = false; lastSig = ''; lastVersion = null;
      $('main').replaceChildren();
    }
    if (!selected && cases.length) selected = cases[0].id;
    const focused = document.activeElement?.dataset?.id;
    $('cases').innerHTML = cases.map((c) => `<div class="case ${c.id === selected ? 'sel' : ''}" data-id="${c.id}" tabindex="0" role="button" aria-pressed="${c.id === selected}" aria-label="${esc((c.name || 'Naam abhi nahi') + ' ka case kholein')}">
      <div class="n">${esc(c.name || 'Naam abhi nahi')}${c.blockers ? `<span class="badge b-bad">${c.blockers} rukawat</span>` : ''}${c.consent ? '' : '<span class="badge b-warn">consent baaki</span>'}</div>
      <div class="s">${[c.district, c.channel, 'v' + c.version].filter(Boolean).map(esc).join(' · ')}</div>
      <div class="bar"><i style="width:${c.readiness_pct}%"></i></div><div class="s">${c.readiness_pct}% · ${esc(c.next_step_hi)}</div></div>`).join('')
      || '<div class="empty">Abhi koi case nahi</div>';
    if (focused) Array.from($('cases').children).find(item => item.dataset.id === focused)?.focus({preventScroll:true});
  }

  function taskRow(t) {
    const fix = t.key.startsWith('fix_');
    const due = t.due_at ? ` · ${new Date(t.due_at).toLocaleDateString('hi-IN')} tak` : '';
    return `<div class="task ${fix ? 'fix' : ''}"><span class="dot d-${t.status}"></span>
      <div><b>${esc(t.title_hi)}</b> <span class="badge ${STATUS_BADGE[t.status]}">${esc(t.status)}</span>
      ${t.blocker ? `<div class="why">⚠️ ${esc(t.blocker.reason_hi)}</div><div class="fixhi">👉 ${esc(t.blocker.fix_hi)}</div>` : ''}</div>
      <div class="own">${esc(OWNER_HI[t.owner] || t.owner)}${due}
      ${fix && t.status !== 'done' && t.corrective_for && blockerOf(t) !== 'FUNDING_GAP' && !NEEDS_NEW_DOC.includes(blockerOf(t)) ? `<br><button data-resolve="${esc(blockerOf(t))}">Ho gaya ✓</button>` : ''}
      ${fix && t.status !== 'done' && NEEDS_NEW_DOC.includes(blockerOf(t)) ? '<br><span class="fixhi">sahi kagaz ki photo chat mein aane par hatega</span>' : ''}</div></div>`;
  }
  const VERDICT = { ok: ['b-ok', '✓ GPS + samay mila'], thin_evidence: ['b-mut', 'GPS/samay nahi (WhatsApp)'],
    needs_review: ['b-bad', '⚠ dekhna hoga'], accepted_by_person: ['b-ok', '✓ worker ne maana'] };
  function photoCheck(x) {
    const k = x.check; if (!k) return '';
    const [cls, label] = VERDICT[k.verdict] || ['b-mut', k.verdict];
    return `<div><span class="badge ${cls}">${esc(label)}</span></div>` +
      (k.verdict === 'needs_review' ? `<div class="fixhi">${(k.reasons_hi || []).map(esc).join('<br>')}</div>
        <button data-accept-photo="${esc(k.phash)}">Dekh liya, stage maanein ✓</button>` : '');
  }
  const qrHtml = {};  // case id -> signed QR, kept across re-renders
  let currentTasks = [];
  function blockerOf(fixTask) { const b = currentTasks.find((x) => x.key === fixTask.corrective_for); return b && b.blocker ? b.blocker.type : ''; }

  function orderTasks(tasks) {
    const main = tasks.filter((t) => !t.key.startsWith('fix_')), out = [];
    main.forEach((t) => { out.push(t); tasks.filter((f) => f.corrective_for === t.key).forEach((f) => out.push(f)); });
    return out;
  }

  async function loadCase() {
    if (!selected) return;
    const requested = selected;
    let d;
    try { d = await api('/api/cases/' + selected); } catch (e) { if (requested === selected) { selected = null; assisted = false; lastSig = ''; } return; }
    if (requested !== selected) return;
    const c = d.case, p = d.passport;
    const sig = [c.id, c.version, d.events.length, c.demo_clock_days, assisted].join('|');
    if (sig === lastSig) return;  // nothing changed: keep the page still (no image reloads)
    lastSig = sig;
    currentTasks = c.tasks;
    if (lastVersion !== null && lastVersion !== c.version && lastVersion !== -1) {
      // only what happened since the last look: an older re-plan is not news
      const fresh = lastTop ? d.events.slice(0, Math.max(0, d.events.findIndex((e) => e.ts === lastTop.ts && e.type === lastTop.type))) : [];
      const ev = fresh.find((e) => e.type === 'REPLANNED' || e.type === 'BLOCKER_RAISED');
      if (ev && ev.payload && ev.payload.diff_hi) toast('Case v' + c.version + ': ' + ev.payload.diff_hi);
    }
    lastVersion = c.version; lastTop = d.events[0] || null;
    const f = c.facts;
    const approvals = d.approvals.map((a) => `<tr><td>${esc(a.action)}</td><td>v${a.case_version}</td><td>${esc(a.by)}</td><td>${a.voided_at ? '<span class="badge b-warn">radd — case badla</span>' : '<span class="badge b-ok">valid</span>'}</td></tr>`).join('');
    const cash = d.cash ? d.cash.rows.map((r) => `<tr class="${r.shortfall_inr ? 'gap' : ''}"><td>Stage ${r.stage}</td><td>${inr(r.cost_inr)}</td><td>${inr(r.inflow_inr)}</td><td>${inr(r.balance_inr)}</td></tr>`).join('') : '';
    const screening = d.screening.map((r) => `<li><b>${esc(r.scheme)}</b> <span class="badge ${r.status === 'POTENTIAL_MATCH' ? 'b-ok' : r.status === 'UNVERIFIED' ? 'b-warn' : 'b-bad'}" title="${esc(r.status)}">${esc(SCHEME_HI[r.status] || r.status)}</span>
      ${r.assistance_inr ? inr(r.assistance_inr) : ''} ${r.unknown_fields.length ? `<span class="fixhi" title="${esc(r.unknown_fields.join(', '))}">· ${r.unknown_fields.length} jaankari baaki</span>` : ''}
      ${r.hits.map((h) => `<div class="fixhi">• ${esc(h.text_hi)}</div>`).join('')}<div class="fixhi">${esc(r.citation.split(' — ')[0])} <a class="cite" target="_blank" rel="noopener" href="${esc((r.citation.match(/https?:\/\/[^\s,]+/) || ['#'])[0])}">source ↗</a></div></li>`).join('');
    const docs = c.documents.map((x) => `<div class="doc">${x.url ? `<a href="${esc(x.url)}" target="_blank"><img src="${esc(x.url)}" alt="${esc(DOC_HI[x.doc_type] || x.doc_type)}"></a>` : ''}
      <div><b>${esc(DOC_HI[x.doc_type] || x.doc_type)}</b>${x.stage ? ' · stage ' + x.stage : ''}</div><div>${esc(x.name || '')}</div><div class="fixhi">confidence ${Math.round((x.confidence || 0) * 100)}%</div>${photoCheck(x)}</div>`).join('') || '<div class="fixhi">Abhi koi document nahi</div>';
    const events = d.events.map((e) => {
      const pl = e.payload || {};
      const extra = pl.diff_hi || (pl.reference ? pl.reference + ' · ' + (pl.label || '') : '') || (pl.kind || pl.action || pl.scheme || pl.doc_type || (pl.fields ? pl.fields.join(', ') : '') || '');
      const ag = (d.agents || []).find((a) => a.key === e.agent);
      return `<div class="ev ${e.type}"><span class="t">${new Date(e.ts).toLocaleTimeString('hi-IN', { hour: '2-digit', minute: '2-digit' })}</span>
        <div>${ag ? `<span title="${esc(ag.name)}">${ag.icon}</span> ` : ''}${esc(EVENT_HI[e.type] || e.type)} <span class="fixhi">· ${esc(ag ? ag.name : e.actor)}</span>${extra ? `<div class="d">${esc(extra)}</div>` : ''}</div></div>`;
    }).join('');
    $('main').innerHTML = `
      <div class="top"><div><h2>${esc(f.applicant_name || 'Naam abhi nahi')}</h2>
        <div class="meta">${[c.id, 'v' + c.version, c.channel, [f.district, f.state].filter(Boolean).join(' '), c.consent_at ? 'consent ✓' : 'consent baaki', 'demo clock +' + c.demo_clock_days + ' din'].filter(Boolean).map(esc).join(' · ')}</div></div>
        <div class="actions">
          <label class="assist"><input type="checkbox" id="assist" ${assisted ? 'checked' : ''}> Assisted mode</label>
          <button class="fault" data-fault="name_mismatch">Naam mismatch dobara</button>
          <button class="fault" data-fault="office_unavailable">Office band</button>
          <button class="fault" data-fault="instalment_late">Kisht late</button>
          <button class="time" data-skip="30">⏩ +30 din</button>
          <a class="btn" target="_blank" href="/pack/${encodeURIComponent(c.id)}">Readiness pack</a>
          <button data-reset="1">Reset demo</button>
        </div></div>
      ${assisted ? `<div class="card" style="margin-top:10px;border-color:#9fd3c7;background:#f2fbf8">🧑‍💼 <b>Assisted mode:</b> family ke saath baith kar unki taraf se kaam. Har kaam ke liye unki 'Haan' zaroori hai.
        <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">
        <button class="primary" data-assist-action="submit_scheme_application" ${d.can_apply ? '' : 'disabled title="Pehle sabhi jaanch aur paise ka intezaam poora karein"'}>Yojana aavedan (SIMULATED)</button>
        <button class="primary" data-assist-action="share_readiness_pack">Bank / SHG ko pack bhejein (SIMULATED)</button>
        <button class="primary" data-assist-action="book_office_or_janai_cafe_slot">Panchayat / JanAI Café slot (SIMULATED)</button></div></div>` : ''}
      <div class="grid">
        <div>
          <div class="card"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#home"/></svg>Housing Readiness Passport</h3><div class="pp">${p.readiness_pct}%</div><div class="prog"><i style="width:${p.readiness_pct}%"></i></div>
            <ul class="plain">${p.checks.map(([l, ok]) => `<li>${ok ? '✅' : '⏳'} ${esc(l)}</li>`).join('')}</ul>
            <div style="margin-top:6px">👉 <b>Agla kadam:</b> ${esc(p.next_step_hi)}</div><div class="foot">${esc(p.footnote)}</div>
            <div style="margin-top:8px"><button data-sign="1">🔏 Signed passport QR</button></div><div id="qr-out">${qrHtml[c.id] ? (qrHtml[c.id].v === c.version ? qrHtml[c.id].html : '<div class="fixhi">⚠️ Pichhla QR purane case (v' + qrHtml[c.id].v + ') ka tha. Case badla hai — naya QR banayein.</div>') : ''}</div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#clipboard"/></svg>Kaam ki yojana (task plan)</h3>${orderTasks(c.tasks).map(taskRow).join('')}</div>
        </div>
        <div>
          <div class="card"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#shield"/></svg>Yojana jaanch (rules, AI nahi)</h3>${d.scheme_name ? '<b>'+esc(d.scheme_name)+'</b>' : ''}<ul class="plain">${screening}</ul><div class="foot">Gram Sabha / official verification final hai.</div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#rupee"/></svg>Kharcha aur paisa</h3>
            ${d.cost ? `<div>Ghar: <b>${esc(d.cost.house_type)}</b> · kul <b>${inr(d.cost.total_inr)}</b> <span class="badge b-mut">${esc(d.cost.label)}</span></div>` : '<div class="fixhi">Abhi ghar ka size nahi chuna</div>'}
            ${cash ? `<table style="margin-top:6px"><tr><th></th><th>Kharcha</th><th>Aaya</th><th>Bacha</th></tr>${cash}</table>
              ${d.cash.first_shortfall_stage ? `<div class="fixhi">⛔ Paise stage ${d.cash.first_shortfall_stage} par khatam · sabse badi kami ${inr(d.cash.max_shortfall_inr)} (stage ${d.cash.max_shortfall_stage})</div>` : `<div class="fixhi">${d.money.arranged ? '✅ Plan mein kisi stage par kami nahi' : '⏳ SHG manzoori mile tabhi kami poori hogi'}</div>`}
              ${d.cash.pending_gap_inr != null ? '<div class="fixhi">Loan ke bina kami ' + inr(d.cash.pending_gap_inr) + ' · Manzoori ke baad anumaan ' + inr(d.cash.max_shortfall_inr) + '</div>' : ''}
              ${d.cash.loan_inr ? `<div class="fixhi">SHG loan ${inr(d.cash.loan_inr)} · ${d.cash.loan_months} mahine · ~${inr(d.cash.loan_emi_inr)}/mahina · ${d.money.loan_sanctioned ? 'manzoor (SIMULATED)' : 'manzoori baaki'}</div>` : ''}
              ${(d.funding_options || []).map((o) => `<div class="fixhi">• ${esc(o.title_hi)} → ${o.resolves ? 'kami poori' : 'bachegi ' + inr(o.remaining_gap_inr)}${o.emi_hard ? ' · ⚠️ EMI bhaari' : ''}</div>`).join('')}
              <div class="foot">Kisht ka samay = assumption${c.funding_choice ? ' · chuna: ' + esc(d.cash.choices.map(x => ({shg_loan:'SHG loan',own_labour:'Apni mazdoori',reschedule_stage:'Ruk kar bachat'})[x]).join(', ')) : ''}</div>`
              : (d.cost ? '<div class="fixhi">Paise ka plan yojana chunne ke baad banega (koi yojana pehle se maani nahi jaati)</div>' : '')}</div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#file"/></svg>Documents</h3><div class="docs">${docs}</div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#hand"/></svg>Approvals (version-bound)</h3>${approvals ? `<table><tr><th>Kaam</th><th>Version</th><th>Kisne</th><th></th></tr>${approvals}</table>` : '<div class="fixhi">Abhi koi approval nahi</div>'}
            <div class="foot"><span class="sim">SIMULATED — no government, bank or portal system contacted</span></div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#lock"/></svg>Sahmati (DPDP consent ledger)</h3>${(d.consent || []).length ? d.consent.map((x) =>
            `<div>${x.action === 'GIVEN' ? '✅ Sahmati mili' : esc(x.action)} · ${new Date(x.ts).toLocaleString('hi-IN')} · notice ${esc(x.notice_version || '')}
             <div class="fixhi">Uddeshya: ${esc((x.purposes || []).join(', '))} · ${esc(x.channel || '')}</div></div>`).join('') : '<div class="fixhi">Abhi sahmati nahi</div>'}
            <div class="fixhi" style="margin-top:6px">Parivaar chat mein "mera data mitao" likh kar sab mita sakta hai; sirf mitaane ka reference bachta hai.</div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#operator"/></svg>Agents at work</h3><div class="agents">${(d.agents || []).map((a) =>
            `<div class="agent ${a.count ? 'on' : ''}" title="${esc(a.does)}"><div class="ai">${a.icon}</div><div><b>${esc(a.name)}</b>
             <div class="fixhi">${esc(a.does)}</div><div class="fixhi">${a.count} kaam${a.last_type ? ' · aakhri: ' + esc(EVENT_HI[a.last_type] || a.last_type) : ''}</div></div></div>`).join('')}</div></div>
          <div class="card" style="margin-top:14px"><h3><svg class="hi" aria-hidden="true"><use href="/static/icons.svg#search"/></svg>Audit timeline <button data-verify="1" style="float:right">🔗 Chain verify karein</button></h3>
            <div class="fixhi">Har event pichhle event ka SHA-256 hash saath rakhta hai — beech mein koi badlav ho to chain toot jaati hai.</div>
            <div id="verify-out"></div><div class="tl">${events}</div></div>
        </div>
      </div>`;
  }

  const OPS_HI = { turn: 'Poora jawab', understand: 'Samajhna', document: 'Kagaz padhna', reply: 'Jawab likhna',
    devanagari: 'Hindi lipi', listen: 'Voice sunna' };
  async function loadOps() {
    const o = await api('/api/ops');
    const parts = Object.entries(o.ops).map(([k, v]) => `<span>${esc(OPS_HI[k] || k)}: <b>p50 ${v.p50_ms} ms</b> · p95 ${v.p95_ms} ms · ${v.ok}/${v.calls} ok${v.retries ? ' · ' + v.retries + ' retry' : ''}</span>`);
    $('ops').innerHTML = `<span>📈 <b>AI health</b></span>` + (parts.join('') || '<span>abhi koi AI call nahi</span>')
      + `<span>backup model: <b>${o.backup_model_used}</b></span><span>outage pause: <b>${o.outages}</b></span><span>(server start se, message ka koi text nahi rakha jaata)</span>`;
  }
  async function refresh() {
    if (locked) return;  // no prompt loop: the worker unlocks on purpose
    try { await Promise.all([loadCases(), loadImpact(), loadOps().catch(() => {})]); await loadCase(); } catch (e) { /* retry next tick */ }
  }

  document.addEventListener('click', async (e) => {
    if (e.target.id === 'unlock') { locked = false; refresh(); return; }
    const t = e.target.closest('[data-id],[data-fault],[data-skip],[data-reset],[data-resolve],[data-assist-action],[data-accept-photo],[data-verify],[data-sign]');
    if (!t) return;
    try {
      if (t.dataset.id) { $('main').replaceChildren(); assisted = false; selected = t.dataset.id; localStorage.setItem('gs_sel', selected); lastVersion = -1; lastSig = ''; }
      else if (t.dataset.fault) { const r = await api(`/api/faults/${selected}/${t.dataset.fault}`, { method: 'POST' }); toast(r.diff_hi || 'Yeh rukawat pehle se lagi hai — kuch nahi badla.'); lastTop = null; }
      else if (t.dataset.skip) { const r = await api(`/api/time/${selected}/skip?days=${t.dataset.skip}`, { method: 'POST' }); toast(r.fired.length ? r.fired.map((x) => x.text).join('\n') : '30 din aage — koi follow-up baaki nahi'); }
      else if (t.dataset.reset) { if (confirm('Is case ko shuru se karein?')) await api(`/api/demo/reset/${selected}`, { method: 'POST' }); }
      else if (t.dataset.sign) {
        const signing = selected;
        const r = await api(`/api/cases/${signing}/credential`);
        if (selected !== signing || lastVersion !== r.case_version) return;
        qrHtml[selected] = { v: r.case_version, html: `<div class="qr">${r.qr_svg}</div>
          <div class="fixhi">Bank / SHG scan karke jaanch sakte hain ki passport badla nahi gaya (Ed25519 signed Verifiable Credential).</div>
          <a target="_blank" href="${esc(r.short_url)}">${esc(r.short_url)} ↗</a>` };
        const box = document.getElementById('qr-out'); if (box) box.innerHTML = qrHtml[selected].html;
      }
      else if (t.dataset.verify) {
        const target = selected, version = lastVersion;
        const r = await api(`/api/cases/${target}/audit/verify`);
        if (selected !== target || lastVersion !== version) return;
        const out = document.getElementById('verify-out');
        out.innerHTML = r.ok
          ? `<span class="badge b-ok">✓ Chain sahi — ${r.sealed} events sealed${r.legacy ? ', ' + r.legacy + ' purane (seal se pehle)' : ''}</span> <span class="fixhi">head ${esc(r.head.slice(0, 16))}…</span>`
          : `<span class="badge b-bad">✗ Chain tooti — event #${r.broken_at + 1} (${esc(EVENT_HI[r.broken_type] || r.broken_type)}) badla gaya</span>`;
      }
      else if (t.dataset.acceptPhoto) { await api(`/api/cases/${selected}/photo/${t.dataset.acceptPhoto}/accept`, { method: 'POST' }); toast('Stage maan liya gaya'); }
      else if (t.dataset.resolve) { const r = await api(`/api/cases/${selected}/resolve/${t.dataset.resolve}`, { method: 'POST' }); toast(r.diff_hi || 'Ho gaya'); }
      else if (t.dataset.assistAction) {
        const action = t.dataset.assistAction, target = selected, version = lastVersion;
        const notice = action === 'share_readiness_pack' ? 'Bank ko naam, case number, taiyaari, checks, yojana, rukawatein, paise ki kami aur SHG ki rakam aur sthiti dikhegi. ' : '';
        if (!confirm(notice + 'Kya family ne saamne baith kar is kaam ke liye "Haan" kaha hai?')) return;
        await api(`/api/cases/${target}/approve`, { method: 'POST', body: JSON.stringify({ action, version, assisted_consent: true }) });
        const r = await api(`/api/cases/${target}/execute`, { method: 'POST', body: JSON.stringify({ action }) });
        toast('🧾 ' + r.receipt.reference + '\n' + r.receipt.label);
      }
    } catch (err) { toast('Nahi hua: ' + err.message); }
    refresh();
  });
  document.addEventListener('change', async (e) => {
    if (e.target.id !== 'assist') return;
    if (e.target.checked) {
      if (!confirm('Family ki consent li? (Woh saamne hain aur assisted mode ke liye haan kaha hai)')) { e.target.checked = false; return; }
      const target = selected;
      try { await api(`/api/cases/${target}/assisted`, { method: 'POST', body: JSON.stringify({ consent: true }) }); if (target !== selected) return; assisted = true; toast('Assisted mode on — consent audit mein darj'); }
      catch (err) { e.target.checked = false; toast('Nahi hua: ' + err.message); }
    } else assisted = false;
    lastSig = ''; refresh();
  });
  $('cases').addEventListener('keydown', (e) => {  // a case card opens with Enter / Space too
    const t = e.target.closest('[data-id]');
    if (t && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); t.click(); }
  });
  // Every 6 s while the tab is open; nothing while it is hidden (saves data on a phone), at once when it comes back.
  refresh(); setInterval(() => { if (!document.hidden) refresh(); }, 6000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
