/* GharSetu role phones: one WhatsApp number, seven phones. The server decides what each phone sees. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = (n, cls = 'i') => `<svg class="${cls}" aria-hidden="true"><use href="/static/icons.svg#${n}"/></svg>`;
  const now = () => new Date().toLocaleTimeString('hi-IN', { hour: '2-digit', minute: '2-digit' });
  const fmt = (s) => esc(s).replace(/\*([^*\n]+)\*/g, '<b>$1</b>').replace(/(^|\s)_([^_\n]+)_/g, '$1<i>$2</i>');
  const toast = (m) => (window.GSChat ? window.GSChat.toast(m) : alert(m));
  const tokKey = (r) => 'gs_role_tok_' + r;
  const tok = (r) => { try { return sessionStorage.getItem(tokKey(r)); } catch (e) { return null; } };
  const setTok = (r, t) => { try { t ? sessionStorage.setItem(tokKey(r), t) : sessionStorage.removeItem(tokKey(r)); } catch (e) {} };

  let roles = [], current = localStorage.getItem('gs_phone') || 'family', timer = null, lastSig = '', busy = false, familyNew = false;

  async function api(path, opt = {}, role) {
    opt.headers = opt.headers || {};
    if (opt.json !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(opt.json); delete opt.json; }
    if (role && tok(role)) opt.headers['X-Role-Token'] = tok(role);
    const r = await fetch(path, opt); const t = await r.text();
    let j; try { j = JSON.parse(t); } catch (e) { j = { detail: t }; }
    if (!r.ok) { const e = new Error(typeof j.detail === 'string' ? j.detail : 'Request failed'); e.status = r.status; throw e; }
    return j;
  }
  const R = (k) => roles.find((x) => x.role === k) || { role: k, label: k, short: k, phone: '', sees: '', icon: k };

  /* ---------- the switcher ---------- */
  function renderMenu() {
    $('phoneMenu').innerHTML = roles.map((r) => `<button class="ph" role="option" type="button" data-role="${r.role}" aria-selected="${r.role === current}">
      <span class="ic ${r.icon}">${icon(r.icon)}</span><span><b>${esc(r.label)}</b><small>${esc(r.phone)} · synthetic</small></span>
      ${r.role === current ? `<span class="tk">${icon('check', 'i i-sm')}</span>` : r.role === 'family' && familyNew ? '<span class="new" aria-label="naya message"></span>' : '<span></span>'}</button>`).join('');
  }
  function openMenu(open) {
    $('phoneMenu').hidden = !open; $('switchBtn').setAttribute('aria-expanded', String(open));
    if (open) { renderMenu(); const sel = $('phoneMenu').querySelector('[aria-selected="true"]'); if (sel) sel.focus(); }
  }
  $('switchBtn').addEventListener('click', (e) => { e.stopPropagation(); openMenu($('phoneMenu').hidden); });
  $('phoneMenu').addEventListener('click', (e) => { const b = e.target.closest('[data-role]'); if (b) { openMenu(false); choose(b.dataset.role); } });
  document.addEventListener('click', (e) => { if (!$('phoneMenu').hidden && !$('phoneMenu').contains(e.target)) openMenu(false); });
  document.addEventListener('keydown', (e) => {
    if ($('phoneMenu').hidden) return;
    if (e.key === 'Escape') { openMenu(false); $('switchBtn').focus(); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      const items = [...$('phoneMenu').querySelectorAll('.ph')]; const i = items.indexOf(document.activeElement);
      items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus(); e.preventDefault();
    }
  });

  function setFamilyDot(on) { familyNew = on; $('switchDot').hidden = !on; }

  function choose(role) {
    window.GSChat?.stopSpeech?.();
    current = roles.some((r) => r.role === role) ? role : 'family';
    localStorage.setItem('gs_phone', current);
    clearInterval(timer); lastSig = '';
    const r = R(current), fam = current === 'family';
    $('phoneName').textContent = r.label;
    ['log', 'chips', 'composer'].forEach((id) => { $(id).hidden = !fam; $(id).classList.toggle('hidden', !fam); });
    $('roleLog').hidden = fam; $('roleFoot').hidden = fam;
    if (fam) { setFamilyDot(false); window.GSChat && window.GSChat.poll(); window.GSChat && window.GSChat.scroll(); }
    else if (tok(current)) openInbox(); else loginScreen(r);
    renderWho(); renderStory();
  }

  /* ---------- login with a one-time code ---------- */
  function thread(html) { $('roleLog').innerHTML = '<div class="day">Today</div>' + html; }
  function sysNote(r) {
    return `<div class="sys">${icon('lock', 'i i-sm')} This is the phone of <b>${esc(r.label)}</b>. GharSetu sends this phone only: ${esc(r.sees)}</div>`;
  }
  async function loginScreen(r) {
    thread(sysNote(r) + `<div class="row in"><div class="msg card otp" id="otpCard"><div class="card-title">${icon('shield', 'i i-sm')} Login: ${esc(r.short)}</div>
      Sending a one-time code to <b>${esc(r.phone)}</b>…<div class="meta">${now()}</div></div></div>`);
    try {
      const x = await api('/api/role/login', { method: 'POST', json: { role: r.role } });
      if (current !== r.role || !$('otpCard')) return;
      $('otpCard').innerHTML = `<div class="card-title">${icon('shield', 'i i-sm')} GharSetu code</div>
        Your one-time code (shown here in the demo instead of an SMS):<div class="code">${esc(x.demo_code)}</div>
        <label class="sr" for="otpIn">Code</label><input id="otpIn" inputmode="numeric" maxlength="6" autocomplete="one-time-code" value="${esc(x.demo_code)}">
        <div class="rnote" id="otpErr"></div>
        <div class="btns"><button type="button" id="otpGo">Log in</button></div><div class="meta">${now()}</div>`;
      $('otpGo').onclick = async () => {
        try { const v = await api('/api/role/verify', { method: 'POST', json: { role: r.role, code: $('otpIn').value.trim() } }); setTok(r.role, v.token); openInbox(); }
        catch (e) { $('otpErr').textContent = '✗ ' + e.message; }
      };
      $('otpIn').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('otpGo').click(); });
    } catch (e) { if (current === r.role && $('otpCard')) $('otpCard').innerHTML = `<span style="color:#B3203F">${esc(e.message)}</span>`; }
  }

  /* ---------- inbox ---------- */
  async function openInbox() { await refresh(true); clearInterval(timer); timer = setInterval(() => refresh(false), 4000); }
  function card(c) {
    const kv = c.rows.length ? `<div class="kv">${c.rows.map(([k, v]) => `<span>${esc(k)}</span><span>${esc(v)}</span>`).join('')}</div>` : '';
    const hid = c.hidden.length ? `<div class="hid">${icon('eyeoff')} Not shown to this phone: ${c.hidden.map((h) => `<em>${esc(h)}</em>`).join('')}</div>` : '';
    const btns = c.actions.length ? `<div class="btns">${c.actions.map((a) => `<button type="button" class="${esc(a.tone)}" data-act="${esc(a.id)}" data-case="${esc(c.case_id)}">${esc(a.label)}</button>`).join('')}</div>` : '';
    return `<div class="row in"><div class="msg card rc"><div class="rc-h"><span class="rc-ic ic ${esc(c.icon)}">${icon(c.icon)}</span>
      <div class="rc-t">${esc(c.title)}${c.status.label ? `<br><span class="st ${esc(c.status.tone)}">${esc(c.status.label)}</span>` : ''}</div></div>
      ${kv}${c.note ? `<div class="rnote">${fmt(c.note)}</div>` : ''}${hid}${btns}<div class="meta">${now()}</div></div></div>`;
  }
  const EMPTY = {
    operator: 'No cases yet. Start a new case from the family phone.',
    panchayat: 'Nothing for the Panchayat right now.<br><small>A case comes here when the names on a family\'s Aadhaar and land papers differ, or the land is in a late relative\'s name.</small>',
    block: 'No cases yet.',
    bank: 'No cases yet.',
    mason: 'No house under construction yet.<br><small>Stage work comes here after a family\'s application (simulated) is submitted.</small>',
  };
  async function refresh(force) {
    const role = current;
    if (role === 'family' || busy || (!force && document.hidden)) return;
    try {
      const x = await api('/api/role/inbox?lang=' + (localStorage.getItem('gs_lang') === 'hi' ? 'hi' : 'en'), {}, role);
      if (role !== current) return;
      const sig = JSON.stringify(x.cards);
      if (!force && sig === lastSig) return;
      lastSig = sig;
      const keep = $('roleLog').scrollTop, atEnd = keep + $('roleLog').clientHeight >= $('roleLog').scrollHeight - 30;
      thread(sysNote(R(role)) + (x.cards.length ? x.cards.map(card).join('') : `<div class="empty">${EMPTY[role] || 'Nothing here.'}</div>`) + '<div id="roleExtra"></div>');
      $('roleLog').scrollTop = force || atEnd ? $('roleLog').scrollHeight : keep;
    } catch (e) {
      if (e.status === 401) { setTok(role, null); clearInterval(timer); loginScreen(R(role)); }
    }
  }
  function appendMsg(html) {
    const ex = $('roleExtra'); if (!ex) return;
    ex.insertAdjacentHTML('beforeend', `<div class="row in"><div class="msg card">${html}<div class="meta">${now()}</div></div></div>`);
    $('roleLog').scrollTop = $('roleLog').scrollHeight;
  }

  $('roleLog').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-act]'); if (!b || busy) return;
    const action = b.dataset.act, cid = b.dataset.case, role = current;
    if (action === 'photo') { photoSheet(cid); return; }
    busy = true; b.disabled = true;
    try {
      const r = await api(`/api/role/cases/${encodeURIComponent(cid)}/act`, { method: 'POST', json: { action } }, role);
      if (role !== current) return;
      if (r.open) window.open(r.open, '_blank', 'noopener');
      if (r.short_url) {
        appendMsg(`<div class="qrcard"><div class="card-title">${icon('qr', 'i i-sm')} Signed Housing Readiness Passport</div>
          Ed25519 se signed. Scan karein ya link kholein: koi bhi jaanch sakta hai ki yeh asli hai aur badla nahi gaya.${r.qr_svg}
          <a href="${esc(r.short_url)}" target="_blank" rel="noopener">${esc(r.short_url)}</a></div>`);
      }
      if (r.message) toast(r.message);
      if (!['passport', 'open_dashboard'].includes(action)) { setFamilyDot(true); markStory(action); }
    } catch (err) { toast(err.status === 403 ? 'This phone cannot do that.' : err.message); }
    finally {
      busy = false; b.disabled = false;
      if (role === current && action !== 'passport') { lastSig = ''; refresh(true); }
    }
  });

  /* mason: stage photo from camera / gallery, or one of the synthetic demo photos */
  function photoSheet(cid) {
    const old = document.querySelector('.sheet'); if (old) old.remove();
    const s = document.createElement('div'); s.className = 'sheet'; s.setAttribute('role', 'dialog'); s.setAttribute('aria-label', 'Stage photo bhejein');
    s.innerHTML = `<h3>Stage ki photo bhejein</h3>
      <label>${icon('camera')} Camera / gallery se<input type="file" accept="image/*" capture="environment" class="hidden" id="mpFile"></label>
      ${[1, 2, 3, 4, 5].map((n) => `<button type="button" data-demo="${n}">${icon('file')} Demo photo: stage ${n} (synthetic)</button>`).join('')}
      <button type="button" class="x" data-close="1">Band karein</button>`;
    document.querySelector('.app').appendChild(s);
    s.addEventListener('click', async (e) => {
      const d = e.target.closest('[data-demo]'), x = e.target.closest('[data-close]');
      if (x) { s.remove(); return; }
      if (d) { s.remove(); const blob = await (await fetch(`/samples/stage_${d.dataset.demo}.png`)).blob(); upload(cid, blob, 'image/png'); }
    });
    $('mpFile').addEventListener('change', (e) => { const f = e.target.files[0]; s.remove(); if (f) upload(cid, f, f.type || 'image/jpeg'); });
  }
  async function upload(cid, blob, mime) {
    const fd = new FormData(); fd.append('file', blob, mime === 'image/png' ? 'stage.png' : 'stage.jpg');
    const url = URL.createObjectURL(blob);
    appendMsg(`<img class="photo" src="${url}" alt="stage photo"><div class="rnote">Bheji ja rahi hai, photo jaanch chal rahi hai…</div>`);
    busy = true;
    try {
      const r = await api(`/api/role/cases/${encodeURIComponent(cid)}/photo`, { method: 'POST', body: fd }, 'mason');
      appendMsg(`${r.ok ? '✅' : '📷'} ${esc(r.message)}${(r.reasons || []).length ? '<br>' + r.reasons.map((x) => '• ' + esc(x)).join('<br>') : ''}`);
      if (r.ok) { setFamilyDot(true); markStory('photo'); }
    } catch (e) { appendMsg('✗ ' + esc(e.message)); }
    finally { busy = false; }
  }

  /* ---------- demo reset ---------- */
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-reset]'); if (!b) return;
    if (!confirm('Demo reset: the demo cases of Ramesh and Sunita start again, and your own chat is cleared. Other visitors\' chats are not touched. Continue?')) return;
    try {
      const wt = localStorage.getItem('gs_wtoken');  // set by the dashboard when the server needs a worker token
      const sidNow = localStorage.getItem('gs_sid');
      const r = await api('/api/demo/reset-all', { method: 'POST', headers: Object.assign(wt ? { 'X-Worker-Token': wt } : {}, sidNow ? { 'X-Session-Id': sidNow } : {}) });
      roles.forEach((x) => setTok(x.role, null));
      window.GSChat && window.GSChat.newCase();
      localStorage.removeItem('gs_story');
      toast('Reset done: Ramesh and Sunita start again, your chat is new.');
      choose('family');
    } catch (err) { toast(err.message); }
  });

  /* ---------- desktop guide: who sees what + the demo story ---------- */
  function renderWho() {
    if (!$('whoList')) return;  // the "who sees what" panel is not on every page
    $('whoList').innerHTML = roles.map((r) => `<li class="${r.role === current ? 'me' : ''}" data-role="${r.role}" tabindex="0" role="button" aria-label="${esc(r.label)} ka phone kholein">
      <span class="ic ${r.icon}">${icon(r.icon)}</span><div><b>${esc(r.short)}</b><span>${esc(r.sees)}</span></div></li>`).join('');
  }
  if ($('whoList')) {
    $('whoList').addEventListener('click', (e) => { const li = e.target.closest('[data-role]'); if (li) choose(li.dataset.role); });
    $('whoList').addEventListener('keydown', (e) => { const li = e.target.closest('[data-role]'); if (li && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); choose(li.dataset.role); } });
  }

  const STORY = [
    { role: 'family', t: 'Tell GharSetu where you want to build', d: 'Tap "Start", agree, and say the place, e.g. "Sundarpur, Ranchi, Jharkhand". Then give your monthly income, savings and how much you can invest.' },
    { role: 'family', t: 'Pick a scheme', d: 'GharSetu suggests government housing schemes from official rules, with their sources. Choose the one you want to try for.' },
    { role: 'family', t: 'Send your documents', d: 'Land papers, Aadhaar and PAN (and a caste certificate if the scheme asks for it). A name that does not match stops the case until a corrected paper arrives.',
      samples: [['Aadhaar', '/samples/aadhaar_sample.png'], ['Land papers (name differs)', '/samples/land_record_mismatch.png'],
        ['Corrected land papers', '/samples/land_record_corrected.png'], ['PAN card', '/samples/pan_sample.png'], ['Caste certificate', '/samples/caste_sample.png']] },
    { role: 'family', t: 'Learn how to apply, ask questions', d: 'Once the names match, GharSetu explains the application steps for your scheme and answers your doubts from the official texts.' },
    { role: 'family', t: 'Get the house cost', d: 'Give the exact place, PIN code and number of floors: GharSetu gives an approximate cost with the reasons, and compares it with your money.' },
    { role: 'bank', t: 'Review the funding gap', d: 'For an SHG loan, match the request number in chat. Ask for the summary, approve sharing on the family phone and return here for simulated sanction.' },
    { role: 'family', t: 'Review eligibility', d: 'Tap My status. Missing checks allow a review request only. After checks and funding are complete you can approve a simulated application.' },
  ];
  const story = () => { try { return JSON.parse(localStorage.getItem('gs_story')) || {}; } catch (e) { return {}; } };
  window.addEventListener('gs-new-case', renderStory);
  const STEP_BY_REPLY = { choose_scheme: 0, scheme_chosen: 1, verified: 2, process: 3, cost: 4, application_ready: 5, application_sent: 6 };
  window.addEventListener('gs-reply', (e) => {
    const i = STEP_BY_REPLY[e.detail]; if (i === undefined) return;
    const s = story(); if (s[i]) return; s[i] = 1; localStorage.setItem('gs_story', JSON.stringify(s)); renderStory();
  });
  function markStory(action) { const s = story(); STORY.forEach((x, i) => { if (x.act === action) s[i] = 1; }); localStorage.setItem('gs_story', JSON.stringify(s)); renderStory(); }
  function renderStory() {
    const s = story();
    $('story').innerHTML = STORY.map((x, i) => `<li class="${current === x.role ? 'on' : ''}"><span class="n">${s[i] ? '✓' : i + 1}</span>
      <div><b>${esc(x.t)}</b><small>${esc(x.d)}</small>${x.samples ? `<div class="sample">${x.samples.map(([n, u]) => `<button type="button" data-sample="${u}">${icon('clip', 'i i-sm')} Send ${esc(n)}</button>`).join('')}</div>` : ''}</div>
      <button class="btn btn-quiet btn-sm" type="button" data-go="${x.role}">${esc(R(x.role).short)} ${icon('arrow', 'i i-sm')}</button></li>`).join('');
  }
  $('story').addEventListener('click', (e) => {
    const g = e.target.closest('[data-go]'), sm = e.target.closest('[data-sample]');
    if (g) choose(g.dataset.go);
    if (sm) { choose('family'); window.GSChat.sendImageUrl(sm.dataset.sample).catch(() => toast('Sample unavailable. Reconnect and try again.')); }
  });

  api('/api/roles').then((x) => { roles = x.roles; choose(new URLSearchParams(location.search).get('phone') || current); })
    .catch(() => { $('switchBtn').hidden = true; });
})();
