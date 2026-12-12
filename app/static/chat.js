/* GharSetu family chat: WhatsApp-style web channel with offline queue, voice notes and cards. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const log = $('log'), text = $('text'), action = $('action');
  const LS = { sid: 'gs_sid', hist: 'gs_hist', queue: 'gs_queue', trace: 'gs_trace' };
  const uid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));
  let sid = localStorage.getItem(LS.sid) || (localStorage.setItem(LS.sid, uid()), localStorage.getItem(LS.sid));
  let hist = load(LS.hist, []), queue = load(LS.queue, []);
  let showTrace = localStorage.getItem(LS.trace) === '1' || location.search.includes('trace=1');
  let flushing = false;

  function load(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }
  function save() {
    // photos stay on screen but are not kept in phone storage (a few photos would fill it)
    const slim = hist.slice(-120).map((m) => (m.img && m.img.length > 4096 ? Object.assign({}, m, { img: null, text: m.text || '📷 Photo bheji' }) : m));
    try { localStorage.setItem(LS.hist, JSON.stringify(slim)); } catch (e) { hist = hist.slice(-40); }
    try { localStorage.setItem(LS.queue, JSON.stringify(queue)); } catch (e) { toast('Phone ki memory bhar gayi — photo chhoti karein'); }
  }
  const now = () => new Date().toLocaleTimeString('hi-IN', { hour: '2-digit', minute: '2-digit' });
  function esc(s) { return String(s || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
  function fmt(s) {
    return esc(s).replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>')
      .replace(/\*([^*\n]+)\*/g, '<b>$1</b>').replace(/(^|\s)_([^_\n]+)_/g, '$1<i>$2</i>');
  }
  function toast(msg) {
    const t = document.createElement('div'); t.className = 'toast'; t.textContent = msg;
    document.querySelector('.app').appendChild(t); setTimeout(() => t.remove(), 2600);
  }
  const inr = (n) => (n < 0 ? '-₹' : '₹') + Math.abs(n).toLocaleString('en-IN');

  /* ---------- rendering ---------- */
  function tick(m) {
    if (m.dir !== 'out') return '';
    if (m.status === 'pending') return '<span class="tick" title="Offline — bhejna baaki">🕓</span>';
    if (m.status === 'read') return '<span class="tick read" title="Jawab mila">✓✓</span>';
    if (m.status === 'failed') return '<span class="tick" title="Nahi gaya">⚠️</span>';
    return '<span class="tick" title="Bheja">✓</span>';
  }

  function body(m) {
    const d = m.data || {};
    if (m.img) return `<img class="photo" src="${m.img}" alt="photo">` + (m.text ? `<div>${fmt(m.text)}</div>` : '');
    if (m.audio) return `<audio controls preload="none" src="${esc(m.audio)}"></audio>`;
    if (m.kind === 'passport' && d.passport) {
      const p = d.passport;
      const lines = p.checks.map(([label, ok]) => `<li>${ok ? '✅' : '⏳'} ${esc(label)}</li>`).join('')
        + p.open_blockers.map((b) => `<li>⚠️ ${esc(b.reason_hi)}</li>`).join('')
        + p.scheme_status.map((s) => `<li>📋 ${esc(s.scheme)}: ${esc(s.status_hi)}</li>`).join('');
      return `<div class="card-title">🏠 Housing Readiness Passport</div>
        <div>Taiyaari: <b>${p.readiness_pct}%</b></div><div class="progress"><i style="width:${p.readiness_pct}%"></i></div>
        <ul class="checks">${lines}</ul>
        ${p.max_gap_inr ? `<div>💰 Sabse bada gap: <b>${inr(p.max_gap_inr)}</b> (assumption)</div>` : ''}
        <div>👉 <b>Agla kadam:</b> ${esc(p.next_step_hi)}</div>
        <div class="foot">${esc(p.footnote)}</div>
        <button class="speak" data-say="${esc(d.tts_hi || '')}">🔊 Sunao</button>`;
    }
    if (m.kind === 'funding' && d.rows) {
      const rows = d.rows.map((r) => `<tr class="${r.shortfall_inr ? 'gap' : ''}"><td>Stage ${r.stage}</td><td>${inr(r.cost_inr)}</td><td>${inr(r.inflow_inr)}</td><td>${inr(r.balance_inr)}</td></tr>`).join('');
      return `<div class="card-title">💰 Har stage ka paisa</div>
        <table class="cash"><tr><th></th><th>Kharcha</th><th>Aaya</th><th>Bacha</th></tr>${rows}</table>
        ${d.max_gap_inr ? `<div>Sabse bada gap: <b>${inr(d.max_gap_inr)}</b> — stage ${d.stage}. Pehle ke stage chalte rahenge.</div>` : '<div>Kisi stage par kami nahi.</div>'}
        <div class="foot">Yojana kisht ka samay = assumption · kharcha indicative</div>`;
    }
    if (m.kind === 'receipt') {
      return `<div class="receipt">${fmt(m.text)}</div>`;
    }
    const cls = m.kind === 'approval_request' ? 'approval' : m.kind === 'blocker' ? 'blocker' : m.kind === 'role_update' ? 'role_update' : '';
    return cls ? `<div class="${cls}">${fmt(m.text)}</div>` : fmt(m.text);
  }

  function render(m) {
    let row = document.getElementById('m-' + m.id);
    const fresh = !row;
    if (fresh) { row = document.createElement('div'); row.id = 'm-' + m.id; row.className = 'row ' + m.dir; }
    let btns = '';
    if (m.buttons && m.buttons.length) {
      btns = '<div class="btns">' + m.buttons.map((b) => {
        const chosen = m.chosen === b.id;
        return `<button data-mid="${m.id}" data-bid="${esc(b.id)}" data-title="${esc(b.title)}" ${m.chosen ? 'disabled' : ''} class="${chosen ? 'chosen' : ''}">${chosen ? '✔ ' : ''}${esc(b.title)}</button>`;
      }).join('') + '</div>';
    }
    const card = ['passport', 'funding'].includes(m.kind) && m.data ? ' card' : '';
    row.innerHTML = `<div class="msg${card}">${body(m)}${btns}<div class="meta">${m.time || ''} ${tick(m)}</div></div>`;
    if (fresh) log.appendChild(row);
    if (m.trace && showTrace) {
      let t = document.getElementById('t-' + m.id);
      if (!t) { t = document.createElement('div'); t.id = 't-' + m.id; t.className = 'trace'; row.after(t); }
      t.textContent = '⚙ ' + m.trace.join('  →  ');
    }
  }

  function add(m) { m.id = m.id || uid(); m.time = m.time || now(); hist.push(m); save(); render(m); scroll(); return m; }
  function update(id, patch) { const m = hist.find((x) => x.id === id); if (m) { Object.assign(m, patch); save(); render(m); } }
  function scroll() { log.scrollTop = log.scrollHeight; }

  function typing(on) {
    let t = $('typing');
    if (on && !t) { t = document.createElement('div'); t.id = 'typing'; t.className = 'row in'; t.innerHTML = '<div class="msg"><span class="typing"><i></i><i></i><i></i></span></div>'; log.appendChild(t); scroll(); }
    if (!on && t) t.remove();
  }

  function showReplies(replies, trace) {
    replies.forEach((r, i) => {
      const m = { dir: 'in', kind: r.kind, text: r.text, buttons: r.buttons, data: r.data };
      if (r.type === 'audio') { m.audio = r.url; m.kind = 'audio'; }
      if (i === replies.length - 1 && trace) m.trace = trace;
      add(m);
    });
  }

  /* ---------- sending with offline queue ---------- */
  function enqueue(item, bubble) {
    const m = add(Object.assign({ dir: 'out', status: navigator.onLine ? 'sent' : 'pending' }, bubble));
    queue.push(Object.assign({ qid: m.id, msg_id: uid() }, item)); save();
    if (!navigator.onLine) toast('Offline hain — network aate hi message chala jayega 🕓');
    flush();
  }

  async function dataUrlToBlob(u) { return (await fetch(u)).blob(); }

  async function flush() {
    if (flushing || !navigator.onLine || !queue.length) return;
    flushing = true;
    try {
      while (queue.length && navigator.onLine) {
        const q = queue[0];
        update(q.qid, { status: 'sent' });
        typing(true);
        let res;
        try {
          if (q.file) {
            const fd = new FormData();
            fd.append('msg_id', q.msg_id); fd.append('kind', q.kind);
            fd.append('file', await dataUrlToBlob(q.file), q.kind === 'audio' ? 'voice.wav' : 'photo.jpg');
            res = await fetch('/api/channel/inbound', { method: 'POST', headers: { 'X-Session-Id': sid }, body: fd });
          } else {
            res = await fetch('/api/channel/inbound', { method: 'POST', headers: { 'X-Session-Id': sid, 'Content-Type': 'application/json' },
              body: JSON.stringify({ msg_id: q.msg_id, text: q.text, button_id: q.button_id }) });
          }
        } catch (e) { update(q.qid, { status: 'pending' }); typing(false); break; } // network dropped: keep it queued
        typing(false);
        queue.shift(); save();
        const j = await res.json().catch(() => ({ replies: [] }));
        update(q.qid, { status: res.ok || res.status === 429 ? 'read' : 'failed' });
        showReplies(j.replies || [], j.trace);
      }
    } finally { flushing = false; typing(false); }
  }

  function sendText(t) { t = t.trim(); if (!t) return; enqueue({ text: t }, { text: t }); }
  function sendButton(id, title) {
    if (id === 'script:deva' || id === 'script:latn') setScript(id.slice(7));
    enqueue({ button_id: id }, { text: title });
  }

  /* ---------- script: Roman Hinglish or हिंदी लिपि (the server converts replies) ---------- */
  const CHIP_TEXT = {
    latn: ['Mera status', 'Documents', 'Kharcha kitna?', 'Sunao', 'Message likhein'],
    deva: ['मेरा स्टेटस', 'कागज़', 'खर्चा कितना?', 'सुनाओ', 'संदेश लिखें'],
  };
  function setScript(s) {
    localStorage.setItem('gs_script', s);
    const t = CHIP_TEXT[s] || CHIP_TEXT.latn;
    [...$('chips').querySelectorAll('button span')].forEach((b, i) => { b.textContent = t[i]; });
    $('text').placeholder = t[4];
    $('btnScript').textContent = s === 'deva' ? 'A' : 'अ';
    $('btnScript').setAttribute('aria-pressed', s === 'deva' ? 'true' : 'false');
  }
  setScript(localStorage.getItem('gs_script') || 'latn');

  /* ---------- photos (compressed for slow networks) ---------- */
  async function compress(file) {
    try {
      const bmp = await createImageBitmap(file);
      const k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
      const c = document.createElement('canvas'); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
      c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
      return c.toDataURL('image/jpeg', 0.82);
    } catch (e) {
      return new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(file); });
    }
  }
  async function onPhoto(ev) {
    const f = ev.target.files && ev.target.files[0]; ev.target.value = '';
    if (!f) return;
    const url = await compress(f);
    enqueue({ kind: 'image', file: url }, { img: url });
  }
  $('file').addEventListener('change', onPhoto);
  $('cam').addEventListener('change', onPhoto);

  /* ---------- voice: hold to record ---------- */
  let rec = null, startX = 0, holding = false;
  function blobToDataUrl(b) { return new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(b); }); }
  async function recStart(e) {
    if (text.value.trim()) return;
    e.preventDefault(); startX = e.clientX || 0; holding = true;
    try {
      rec = await window.VaaniVoice.start({ maxSeconds: 30, onTick: (s) => { $('recsec').textContent = s; },
        onLevel: (l) => { $('lvl').style.width = Math.round(l * 100) + '%'; } });
    } catch (err) { toast('Mic nahi mila — likh kar bhejein'); rec = null; holding = false; return; }
    if (!holding) { rec.cancel(); rec = null; toast('Bolne ke liye 🎤 dabaa kar rakhein'); return; }
    action.classList.add('rec'); $('bar').classList.add('hidden'); $('recbar').classList.add('on'); $('recsec').textContent = '0';
    rec.result.then(async (r) => {
      const url = await blobToDataUrl(r.wav);
      enqueue({ kind: 'audio', file: url }, { audio: url });
    }).catch((err) => { if (err.message !== 'cancelled') toast('Recording bahut chhoti thi — dobara bolein'); });
  }
  function recEnd(cancel) {
    holding = false;
    action.classList.remove('rec'); $('bar').classList.remove('hidden'); $('recbar').classList.remove('on');
    if (!rec) return; const r = rec; rec = null; cancel ? r.cancel() : r.stop();
  }
  action.addEventListener('pointerdown', (e) => { if (!text.value.trim()) recStart(e); });
  action.addEventListener('pointerup', (e) => {
    if (text.value.trim()) { sendText(text.value); text.value = ''; setAction(); return; }
    recEnd(startX - (e.clientX || 0) > 80);
  });
  action.addEventListener('pointerleave', () => { if (rec) recEnd(true); });
  const ICON = (n) => `<svg class="i i-lg" aria-hidden="true"><use href="/static/icons.svg#${n}"/></svg>`;
  function setAction() {
    if (!text.value) text.style.height = '';
    const typed = !!text.value.trim();
    if (action.dataset.mode !== (typed ? 'send' : 'mic')) { action.dataset.mode = typed ? 'send' : 'mic'; action.innerHTML = ICON(typed ? 'send' : 'mic'); }
    action.setAttribute('aria-label', typed ? 'Bhejein' : 'Voice note (dabaa kar rakhein)');
  }
  text.addEventListener('input', () => { setAction(); text.style.height = 'auto'; text.style.height = Math.min(110, text.scrollHeight) + 'px'; });
  text.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendText(text.value); text.value = ''; setAction(); } });

  /* ---------- read aloud (browser voice; Gnani Timbre audio comes as an audio reply when live) ---------- */
  function say(t) {
    if (!('speechSynthesis' in window)) { toast('Is phone par padh kar sunana uplabdh nahi'); return; }
    const clean = String(t).replace(/[*_]/g, '').replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, '').replace(/https?:\/\/\S+/g, '');
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(clean); u.lang = 'hi-IN'; u.rate = 0.95;
    const v = speechSynthesis.getVoices().find((x) => x.lang && x.lang.toLowerCase().startsWith('hi')); if (v) u.voice = v;
    speechSynthesis.speak(u);
  }

  /* ---------- clicks ---------- */
  log.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.say !== undefined) { say(b.dataset.say || b.closest('.msg').innerText); return; }
    if (b.dataset.bid) {
      const m = hist.find((x) => x.id === b.dataset.mid);
      if (m && m.chosen) return;
      if (m) update(m.id, { chosen: b.dataset.bid });
      if (b.dataset.bid === '__start') sendText('namaste'); else sendButton(b.dataset.bid, b.dataset.title);
    }
  });
  $('chips').addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.send) sendText(b.dataset.send);
    else if (b.dataset.docs) $('file').click();
    else if (b.dataset.speak) {
      const last = [...hist].reverse().find((m) => m.dir === 'in' && m.text);
      if (last) say((last.data && last.data.tts_hi) || last.text);
    }
  });
  $('btnScript').addEventListener('click', () => {
    const next = localStorage.getItem('gs_script') === 'deva' ? 'latn' : 'deva';
    sendButton('script:' + next, next === 'deva' ? 'हिंदी लिपि में' : 'English letters');
  });
  $('btnTrace').addEventListener('click', () => {
    closeMenu();
    showTrace = !showTrace; localStorage.setItem(LS.trace, showTrace ? '1' : '0');
    toast(showTrace ? 'Agent trace on' : 'Agent trace off'); redraw();
  });
  function newCase() { sid = uid(); localStorage.setItem(LS.sid, sid); hist = []; queue = []; save(); setScript('latn'); redraw(); }
  $('btnNew').addEventListener('click', () => {
    closeMenu();
    if (confirm('Naya family case shuru karein? Ye chat saaf ho jayegi.')) newCase();
  });
  /* header menu */
  const menu = $('menu');
  function closeMenu() { menu.hidden = true; $('btnMenu').setAttribute('aria-expanded', 'false'); }
  $('btnMenu').addEventListener('click', (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; $('btnMenu').setAttribute('aria-expanded', String(!menu.hidden)); });
  document.addEventListener('click', (e) => { if (!menu.hidden && !menu.contains(e.target)) closeMenu(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenu(); });
  menu.addEventListener('click', (e) => { if (e.target.closest('a,button')) setTimeout(closeMenu, 0); });

  /* ---------- connectivity + follow-up polling ---------- */
  function setStatus() {
    const s = $('status');
    s.textContent = navigator.onLine ? 'Business account · online' : 'offline — messages queue mein';
    s.className = navigator.onLine ? '' : 'off';
  }
  window.addEventListener('online', () => { setStatus(); queue.forEach((q) => update(q.qid, { status: 'sent' })); flush(); });
  window.addEventListener('offline', setStatus);
  async function poll() {
    if (!navigator.onLine || document.hidden) return;
    try {
      const r = await fetch('/api/channel/poll', { headers: { 'X-Session-Id': sid } });
      const j = await r.json(); if (j.replies && j.replies.length) showReplies(j.replies);
    } catch (e) { /* next round */ }
  }
  setInterval(poll, 10000);

  function redraw() {
    log.innerHTML = '<div class="day">Aaj</div>';
    if (!hist.length) {
      add({ dir: 'in', kind: 'intro', text: 'Namaste 🙏 Main GharSetu hoon. Zameen se pakka ghar tak — yojana, documents, kharcha, paisa — har kadam mein saath.\nLikh kar ya 🎤 dabaa kar bol kar baat karein.',
        buttons: [{ id: '__start', title: 'Shuru karein 👋' }] });
      return;
    }
    hist.forEach(render); scroll();
  }
  /* hooks for the role phones (roles.js) */
  async function sendImageUrl(url) {
    const blob = await (await fetch(url)).blob();
    const data = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(blob); });
    enqueue({ kind: 'image', file: data }, { img: data });
  }
  window.GSChat = { poll, newCase, sendImageUrl, sendText, toast, scroll };

  setStatus(); redraw(); setAction(); flush();
})();
