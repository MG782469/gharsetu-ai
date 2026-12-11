/* GharSetu worker dashboard: live view of every case, demo fault buttons, assisted mode. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const inr = (n) => (n == null ? '—' : (n < 0 ? '-₹' : '₹') + Math.abs(n).toLocaleString('en-IN'));
  const EVENT_HI = { CASE_OPENED: 'Case khula', CONSENT: 'Sahmati mili', FACTS_UPDATED: 'Jaankari update', DOCUMENT_ADDED: 'Document mila',
    BLOCKER_RAISED: 'Rukawat mili', REPLANNED: 'Plan dobara bana', SCREENED: 'Yojana jaanch', SCHEME_CHOSEN: 'Yojana chuni',
    COST_PLANNED: 'Kharcha nikala', FUNDING_PLANNED: 'Paise ka plan', FUNDING_CHOSEN: 'Funding option chuna', APPROVED: 'Haan mili',
    APPROVALS_VOIDED: 'Purani Haan radd (case badla)', ACTION_SIMULATED: 'Kaam hua (SIMULATED)', FAULT_INJECTED: 'Demo: rukawat daali',
    FOLLOWUP_SENT: 'Yaad dilaaya', TIME_SKIP: 'Demo: samay aage', LLM_FALLBACK: 'AI fallback (rules se jawab)', ASSISTED_MODE: 'Assisted mode (worker)' };
  const OWNER_HI = { family: 'Parivaar', panchayat: 'Panchayat', circle_office: 'Circle office', janai_cafe: 'JanAI Café', mason: 'Mistri', agent: 'GharSetu' };
  const STATUS_BADGE = { done: 'b-ok', blocked: 'b-bad', paused: 'b-mut', todo: 'b-todo', in_progress: 'b-todo' };
  let asking = false, locked = false;
  function showLocked() {
    $('main').innerHTML = '<div class="card empty">🔒 Ye dashboard JanAI Café worker ke liye hai. <button id="unlock">Token daalein</button></div>';
  }
  const NEEDS_NEW_DOC = ['DOCUMENT_MISMATCH', 'OWNER_NOT_APPLICANT'];
  let lastSig = '', selected = localStorage.getItem('gs_sel'), token = localStorage.getItem('gs_wtoken') || '', assisted = false, lastVersion = null;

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
    if (!selected && cases.length) selected = cases[0].id;
    $('cases').innerHTML = cases.map((c) => `<div class="case ${c.id === selected ? 'sel' : ''}" data-id="${c.id}">
      <div class="n">${esc(c.name || 'Naam abhi nahi')}${c.blockers ? `<span class="badge b-bad">${c.blockers} rukawat</span>` : ''}${c.consent ? '' : '<span class="badge b-warn">consent baaki</span>'}</div>
      <div class="s">${esc(c.district || '')} · ${esc(c.channel)} · v${c.version}</div>
      <div class="bar"><i style="width:${c.readiness_pct}%"></i></div><div class="s">${c.readiness_pct}% · ${esc(c.next_step_hi)}</div></div>`).join('')
      || '<div class="empty">Abhi koi case nahi</div>';
  }

  function taskRow(t) {
    const fix = t.key.startsWith('fix_');
    const due = t.due_at ? ` · ${new Date(t.due_at).toLocaleDateString('hi-IN')} tak` : '';
    return `<div class="task ${fix ? 'fix' : ''}"><span class="dot d-${t.status}"></span>
      <div><b>${esc(t.title_hi)}</b> <span class="badge ${STATUS_BADGE[t.status]}">${esc(t.status)}</span>
      ${t.blocker ? `<div class="why">⚠️ ${esc(t.blocker.reason_hi)}</div><div class="fixhi">👉 ${esc(t.blocker.fix_hi)}</div>` : ''}</div>
      <div class="own">${esc(OWNER_HI[t.owner] || t.owner)}${due}
      ${fix && t.status !== 'done' && t.corrective_for && !NEEDS_NEW_DOC.includes(blockerOf(t)) ? `<br><button data-resolve="${esc(blockerOf(t))}">Ho gaya ✓</button>` : ''}
      ${fix && t.status !== 'done' && NEEDS_NEW_DOC.includes(blockerOf(t)) ? '<br><span class="fixhi">sahi kagaz ki photo chat mein aane par hatega</span>' : ''}</div></div>`;
  }
  let currentTasks = [];
  function blockerOf(fixTask) { const b = currentTasks.find((x) => x.key === fixTask.corrective_for); return b && b.blocker ? b.blocker.type : ''; }

  function orderTasks(tasks) {
    const main = tasks.filter((t) => !t.key.startsWith('fix_')), out = [];
    main.forEach((t) => { out.push(t); tasks.filter((f) => f.corrective_for === t.key).forEach((f) => out.push(f)); });
    return out;
  }

  async function loadCase() {
    if (!selected) return;
    let d;
    try { d = await api('/api/cases/' + selected); } catch (e) { selected = null; return; }
    const c = d.case, p = d.passport;
    const sig = [c.id, c.version, d.events.length, c.demo_clock_days, assisted].join('|');
    if (sig === lastSig) return;  // nothing changed: keep the page still (no image reloads)
    lastSig = sig;
    currentTasks = c.tasks;
    if (lastVersion !== null && lastVersion !== c.version && lastVersion !== -1) {
      const ev = d.events.find((e) => e.type === 'REPLANNED' || e.type === 'BLOCKER_RAISED');
      if (ev && ev.payload && ev.payload.diff_hi) toast('Case v' + c.version + ': ' + ev.payload.diff_hi);
    }
    lastVersion = c.version;
    const f = c.facts;
    const approvals = d.approvals.map((a) => `<tr><td>${esc(a.action)}</td><td>v${a.case_version}</td><td>${esc(a.by)}</td><td>${a.voided_at ? '<span class="badge b-warn">radd — case badla</span>' : '<span class="badge b-ok">valid</span>'}</td></tr>`).join('');
    const cash = d.cash ? d.cash.rows.map((r) => `<tr class="${r.shortfall_inr ? 'gap' : ''}"><td>Stage ${r.stage}</td><td>${inr(r.cost_inr)}</td><td>${inr(r.inflow_inr)}</td><td>${inr(r.balance_inr)}</td></tr>`).join('') : '';
    const screening = d.screening.map((r) => `<li><b>${esc(r.scheme)}</b> <span class="badge ${r.status === 'POTENTIAL_MATCH' ? 'b-ok' : r.status === 'UNVERIFIED' ? 'b-warn' : 'b-bad'}">${esc(r.status)}</span>
      ${r.assistance_inr ? inr(r.assistance_inr) : ''} ${r.unknown_fields.length ? `<span class="fixhi" title="${esc(r.unknown_fields.join(', '))}">· ${r.unknown_fields.length} jaankari baaki</span>` : ''}
      ${r.hits.map((h) => `<div class="fixhi">• ${esc(h.text_hi)}</div>`).join('')}<div class="fixhi">${esc(r.citation.split(' — ')[0])} <a class="cite" target="_blank" rel="noopener" href="${esc((r.citation.match(/https?:\/\/[^\s,]+/) || ['#'])[0])}">source ↗</a></div></li>`).join('');
    const docs = c.documents.map((x) => `<div class="doc">${x.url ? `<a href="${esc(x.url)}" target="_blank"><img src="${esc(x.url)}" alt="${esc(x.doc_type)}"></a>` : ''}
      <div><b>${esc(x.doc_type)}</b></div><div>${esc(x.name || '')}</div><div class="fixhi">confidence ${Math.round((x.confidence || 0) * 100)}%</div></div>`).join('') || '<div class="fixhi">Abhi koi document nahi</div>';
    const events = d.events.map((e) => {
      const pl = e.payload || {};
      const extra = pl.diff_hi || (pl.reference ? pl.reference + ' · ' + (pl.label || '') : '') || (pl.kind || pl.action || pl.scheme || pl.doc_type || (pl.fields ? pl.fields.join(', ') : '') || '');
      return `<div class="ev ${e.type}"><span class="t">${new Date(e.ts).toLocaleTimeString('hi-IN', { hour: '2-digit', minute: '2-digit' })}</span>
        <div>${esc(EVENT_HI[e.type] || e.type)} <span class="fixhi">· ${esc(e.actor)}</span>${extra ? `<div class="d">${esc(extra)}</div>` : ''}</div></div>`;
    }).join('');
    $('main').innerHTML = `
      <div class="top"><div><h2>${esc(f.applicant_name || 'Naam abhi nahi')}</h2>
        <div class="meta">${esc(c.id)} · v${c.version} · ${esc(c.channel)} · ${esc(f.district || '')} ${esc(f.state || '')} · ${c.consent_at ? 'consent ✓' : 'consent baaki'} · demo clock +${c.demo_clock_days} din</div></div>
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
        <button class="primary" data-assist-action="submit_scheme_application">Yojana aavedan (SIMULATED)</button>
        <button class="primary" data-assist-action="share_readiness_pack">Bank / SHG ko pack bhejein (SIMULATED)</button>
        <button class="primary" data-assist-action="book_office_or_janai_cafe_slot">Panchayat / JanAI Café slot (SIMULATED)</button></div></div>` : ''}
      <div class="grid">
        <div>
          <div class="card"><h3>🏠 Housing Readiness Passport</h3><div class="pp">${p.readiness_pct}%</div><div class="prog"><i style="width:${p.readiness_pct}%"></i></div>
            <ul class="plain">${p.checks.map(([l, ok]) => `<li>${ok ? '✅' : '⏳'} ${esc(l)}</li>`).join('')}</ul>
            <div style="margin-top:6px">👉 <b>Agla kadam:</b> ${esc(p.next_step_hi)}</div><div class="foot">${esc(p.footnote)}</div></div>
          <div class="card" style="margin-top:14px"><h3>🧭 Kaam ki yojana (task plan)</h3>${orderTasks(c.tasks).map(taskRow).join('')}</div>
        </div>
        <div>
          <div class="card"><h3>📋 Yojana jaanch (rules, AI nahi)</h3><ul class="plain">${screening}</ul><div class="foot">Gram Sabha / official verification final hai.</div></div>
          <div class="card" style="margin-top:14px"><h3>💰 Kharcha aur paisa</h3>
            ${d.cost ? `<div>Ghar: <b>${esc(d.cost.house_type)}</b> · kul <b>${inr(d.cost.total_inr)}</b> <span class="badge b-mut">${esc(d.cost.label)}</span></div>` : '<div class="fixhi">Abhi ghar ka size nahi chuna</div>'}
            ${cash ? `<table style="margin-top:6px"><tr><th></th><th>Kharcha</th><th>Aaya</th><th>Bacha</th></tr>${cash}</table><div class="foot">Kisht ka samay = assumption${c.funding_choice ? ' · chuna: ' + esc(c.funding_choice) : ''}</div>` : ''}</div>
          <div class="card" style="margin-top:14px"><h3>📄 Documents</h3><div class="docs">${docs}</div></div>
          <div class="card" style="margin-top:14px"><h3>✋ Approvals (version-bound)</h3>${approvals ? `<table><tr><th>Kaam</th><th>Version</th><th>Kisne</th><th></th></tr>${approvals}</table>` : '<div class="fixhi">Abhi koi approval nahi</div>'}
            <div class="foot"><span class="sim">SIMULATED — no government, bank or portal system contacted</span></div></div>
          <div class="card" style="margin-top:14px"><h3>🕘 Audit timeline</h3><div class="tl">${events}</div></div>
        </div>
      </div>`;
  }

  async function refresh() {
    if (locked) return;  // no prompt loop: the worker unlocks on purpose
    try { await Promise.all([loadCases(), loadImpact()]); await loadCase(); } catch (e) { /* retry next tick */ }
  }

  document.addEventListener('click', async (e) => {
    if (e.target.id === 'unlock') { locked = false; refresh(); return; }
    const t = e.target.closest('[data-id],[data-fault],[data-skip],[data-reset],[data-resolve],[data-assist-action]');
    if (!t) return;
    try {
      if (t.dataset.id) { selected = t.dataset.id; localStorage.setItem('gs_sel', selected); lastVersion = -1; lastSig = ''; }
      else if (t.dataset.fault) { const r = await api(`/api/faults/${selected}/${t.dataset.fault}`, { method: 'POST' }); toast('Rukawat: ' + (r.created.join(', ') || 'pehle se hai') + (r.paused.length ? '\nRuke kaam: ' + r.paused.join(', ') : '')); }
      else if (t.dataset.skip) { const r = await api(`/api/time/${selected}/skip?days=${t.dataset.skip}`, { method: 'POST' }); toast(r.fired.length ? r.fired.map((x) => x.text).join('\n') : '30 din aage — koi follow-up baaki nahi'); }
      else if (t.dataset.reset) { if (confirm('Is case ko shuru se karein?')) await api(`/api/demo/reset/${selected}`, { method: 'POST' }); }
      else if (t.dataset.resolve) { const r = await api(`/api/cases/${selected}/resolve/${t.dataset.resolve}`, { method: 'POST' }); toast(r.diff_hi || 'Ho gaya'); }
      else if (t.dataset.assistAction) {
        const action = t.dataset.assistAction;
        if (!confirm('Kya family ne saamne baith kar is kaam ke liye "Haan" kaha hai?')) return;
        await api(`/api/cases/${selected}/approve`, { method: 'POST', body: JSON.stringify({ action, assisted_consent: true }) });
        const r = await api(`/api/cases/${selected}/execute`, { method: 'POST', body: JSON.stringify({ action }) });
        toast('🧾 ' + r.receipt.reference + '\n' + r.receipt.label);
      }
    } catch (err) { toast('Nahi hua: ' + err.message); }
    refresh();
  });
  document.addEventListener('change', async (e) => {
    if (e.target.id !== 'assist') return;
    if (e.target.checked) {
      if (!confirm('Family ki consent li? (Woh saamne hain aur assisted mode ke liye haan kaha hai)')) { e.target.checked = false; return; }
      try { await api(`/api/cases/${selected}/assisted`, { method: 'POST', body: JSON.stringify({ consent: true }) }); assisted = true; toast('Assisted mode on — consent audit mein darj'); }
      catch (err) { e.target.checked = false; toast('Nahi hua: ' + err.message); }
    } else assisted = false;
    lastSig = ''; refresh();
  });
  refresh(); setInterval(refresh, 4000);
})();
