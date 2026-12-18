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
    const slim = hist.slice(-120).map((m) => (m.img && m.img.length > 4096 ? Object.assign({}, m, { img: null, text: m.text || ui('photoSent') }) : m));
    try { localStorage.setItem(LS.hist, JSON.stringify(slim)); } catch (e) { hist = hist.slice(-40); }
    try { localStorage.setItem(LS.queue, JSON.stringify(queue)); } catch (e) { toast(ui('memFull')); }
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
  const CHECK_EN = ['Land details', 'Documents (Aadhaar + land papers)', 'Names match', 'Scheme check', 'Money arranged (no gap, loan sanctioned)'];
  const inr = (n) => (n < 0 ? '-₹' : '₹') + Math.abs(n).toLocaleString('en-IN');

  /* ---------- interface language: English by default, Hindi on request (the server answers in the same) ---------- */
  const UI = {
    en: { memFull: 'Phone storage is full — send a smaller photo', today: 'Today', yesterday: 'Yesterday', earlier: 'Earlier',
      offlineQ: 'You are offline — the message will go when the network is back 🕓', reconnect: 'connecting… message waiting to be sent',
      busy429: 'Too many messages at once — they will be sent automatically 🕓', busy5xx: 'Server is busy — the message will be sent again automatically 🕓',
      tooBig: 'File is too large — send a smaller photo / voice note', notSent: 'Message not sent — please try again',
      noMic: 'No microphone — please type instead', hold: 'Press and hold 🎤 to speak', short: 'Recording was too short — please speak again',
      voiceKb: 'Hold 🎤 for a voice note, or type a message', noTts: 'Reading aloud is not available on this phone',
      newCase: 'Start a new family case? This chat will be cleared.', online: 'Business account · online',
      offline: 'offline — messages are queued', gap: 'Largest gap', noGap: 'No stage is short of money.',
      cashTitle: '💰 Money at each stage', cashHead: ['Cost', 'In', 'Left'], cashFoot: 'Instalment timing = assumption · costs indicative',
      readiness: 'Readiness', nextStep: 'Next step', readAloud: '🔊 Read aloud', start: 'Start 👋',
      intro: 'Namaste 🙏 I am GharSetu. From your land to a pucca home — schemes, documents, cost — I help at every step.\nType, or hold 🎤 to speak.',
      chips: ['My status', 'Documents', 'House cost', 'Read aloud', 'Type a message'], sendStatus: 'my status', sendCost: 'house cost',
      langBtn: 'हिं', langTitle: 'हिंदी में बात करें', photoSent: '📷 Photo sent', traceOn: 'Agent trace on', traceOff: 'Agent trace off' },
    hi: { memFull: 'Phone ki memory bhar gayi — photo chhoti karein', today: 'Aaj', yesterday: 'Kal', earlier: 'Pehle',
      offlineQ: 'Offline hain — network aate hi message chala jayega 🕓', reconnect: 'jud rahe hain… message bhejna baaki',
      busy429: 'Bahut message ek saath — thodi der mein apne aap bhejenge 🕓', busy5xx: 'Server abhi vyast hai — message apne aap dobara jayega 🕓',
      tooBig: 'File bahut badi hai — chhoti photo / voice note bhejein', notSent: 'Message nahi gaya — dobara bhejein',
      noMic: 'Mic nahi mila — likh kar bhejein', hold: 'Bolne ke liye 🎤 dabaa kar rakhein', short: 'Recording bahut chhoti thi — dobara bolein',
      voiceKb: 'Voice note ke liye 🎤 dabaa kar rakhein, ya likh kar bhejein', noTts: 'Is phone par padh kar sunana uplabdh nahi',
      newCase: 'Naya family case shuru karein? Ye chat saaf ho jayegi.', online: 'Business account · online',
      offline: 'offline — messages queue mein', gap: 'Sabse bada gap', noGap: 'Kisi stage par kami nahi.',
      cashTitle: '💰 Har stage ka paisa', cashHead: ['Kharcha', 'Aaya', 'Bacha'], cashFoot: 'Yojana kisht ka samay = assumption · kharcha indicative',
      readiness: 'Taiyaari', nextStep: 'Agla kadam', readAloud: '🔊 Sunao', start: 'Shuru karein 👋',
      intro: 'Namaste 🙏 Main GharSetu hoon. Zameen se pakka ghar tak — yojana, kagaz, kharcha — har kadam mein saath.\nLikh kar ya 🎤 dabaa kar bol kar baat karein.',
      chips: ['Mera status', 'Kagaz', 'Ghar ka kharcha', 'Sunao', 'Message likhein'], sendStatus: 'mera status', sendCost: 'ghar ka kharcha',
      langBtn: 'EN', langTitle: 'Switch to English', photoSent: '📷 Photo bheji', traceOn: 'Agent trace on', traceOff: 'Agent trace off' },
  };
  let lang = localStorage.getItem('gs_lang') === 'hi' ? 'hi' : 'en';
  const ui = (k) => (UI[lang] || UI.en)[k];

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
      const lines = p.checks.map(([label, ok], i) => `<li>${ok ? '✅' : '⏳'} ${esc(lang === 'hi' ? label : label==='Bina yojana ka faisla' ? 'No scheme selected' : CHECK_EN[i] || label)}</li>`).join('')
        + p.open_blockers.map((b) => `<li>⚠️ ${esc(b.reason_hi)}</li>`).join('')
        + p.scheme_status.map((s) => `<li>📋 ${esc(s.scheme)}: ${esc(lang === 'hi' ? s.status_hi : ({POTENTIAL_MATCH:'Possible match',UNVERIFIED:'Checks pending',LIKELY_EXCLUDED:'Likely excluded'})[s.status] || s.status)}</li>`).join('');
      return `<div class="card-title">🏠 Housing Readiness Passport</div>
        <div>${ui('readiness')}: <b>${p.readiness_pct}%</b></div><div class="progress"><i style="width:${p.readiness_pct}%"></i></div>
        <ul class="checks">${lines}</ul>
        ${p.max_gap_inr ? `<div>💰 ${ui('gap')}: <b>${inr(p.max_gap_inr)}</b> (assumption)</div>` : ''}
        ${lang === 'hi' ? `<div>👉 <b>${ui('nextStep')}:</b> ${esc(p.next_step_hi)}</div>` : ''}
        <div class="foot">${esc(p.footnote)}</div>
        <button class="speak" data-family-qr>${lang==='hi'?'Naya passport QR':'Get latest passport QR'}</button>
        <div aria-live="polite"></div>
        <button class="speak" data-say="${esc(lang === 'hi' ? d.tts_hi || m.text : m.text)}">${ui('readAloud')}</button>`;
    }
    if (m.kind === 'funding' && d.rows) {
      const rows = d.rows.map((r) => `<tr class="${r.shortfall_inr ? 'gap' : ''}"><td>Stage ${r.stage}</td><td>${inr(r.cost_inr)}</td><td>${inr(r.inflow_inr)}</td><td>${inr(r.balance_inr)}</td></tr>`).join('');
      const [h1, h2, h3] = ui('cashHead');
      return `<div class="card-title">${ui('cashTitle')}</div>
        <table class="cash"><tr><th></th><th>${h1}</th><th>${h2}</th><th>${h3}</th></tr>${rows}</table>
        ${d.max_gap_inr ? `<div>${ui('gap')}: <b>${inr(d.max_gap_inr)}</b> — stage ${esc(d.stage)}. ${esc(d.note || '')}</div>` : `<div>${ui('noGap')}</div>`}
        <div class="foot">${ui('cashFoot')}</div>`;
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
        return `<button data-mid="${m.id}" data-bid="${esc(b.id)}" data-title="${esc(b.title)}" ${(m.chosen || m.expired) ? 'disabled' : ''} class="${chosen ? 'chosen' : ''}">${chosen ? '✔ ' : ''}${esc(b.title)}</button>`;
      }).join('') + '</div>';
    }
    if (m.kind==='voice_preview' && m.data?.hindi_alternative) {
      const hint=m.data.location_hint;
      const order=hint==='hindi_alternative'?['hindi_alternative','heard']:['heard','hindi_alternative'];
      btns+='<div class="btns">'+order.map(key=>{
        const label=key==='heard'?'Hinglish':'Hindi';
        const village=m.data.villages?.[key];
        const heading=village?'<strong>'+(lang==='hi'?'Gaon':'Village')+' · '+esc(village)+'</strong><br>':'';
        const mark=key===hint?(lang==='hi'?'Zyada jaankari · ':'More location details · '):'';
        return '<button data-pick="'+key+'" data-source="'+esc(m.id)+'">'+heading+mark+label+' · '+esc(m.data[key])+'</button>';
      }).join('')+'</div>';
    }
    if (m.voiceSource && !m.retried) {
      const label = m.retryProfile === 'hindi' ? 'Gnani · Hindi' : 'Gnani · Hindi + English';
      btns += '<div class="btns"><button data-retry-voice="'+esc(m.id)+'">'+
        (lang==='hi'?'Dobara sunein · ':'Retry clip · ')+label+'</button></div>';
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

  /* day dividers: "Aaj", "Kal" or the date, from when each message was really sent */
  let lastDay = null;
  const dayKey = (m) => (m.ts ? new Date(m.ts).toDateString() : 'old');
  function dayLabel(m) {
    if (!m.ts) return ui('earlier');
    const d = new Date(m.ts), t = new Date(), y = new Date(Date.now() - 864e5);
    if (d.toDateString() === t.toDateString()) return ui('today');
    if (d.toDateString() === y.toDateString()) return ui('yesterday');
    return d.toLocaleDateString(lang === 'hi' ? 'hi-IN' : 'en-IN', { day: 'numeric', month: 'long' });
  }
  function divider(m) {
    if (dayKey(m) === lastDay) return;
    lastDay = dayKey(m);
    const d = document.createElement('div'); d.className = 'day'; d.textContent = dayLabel(m); log.appendChild(d);
  }
  function add(m) { m.id = m.id || uid(); m.time = m.time || now(); m.ts = m.ts || Date.now(); hist.push(m); save(); divider(m); render(m); scroll(); return m; }
  function update(id, patch) { const m = hist.find((x) => x.id === id); if (m) { Object.assign(m, patch); save(); render(m); } }
  function scroll() { log.scrollTop = log.scrollHeight; }

  function typing(on) {
    let t = $('typing');
    if (on && !t) { t = document.createElement('div'); t.id = 'typing'; t.className = 'row in'; t.innerHTML = '<div class="msg"><span class="typing"><i></i><i></i><i></i></span></div>'; log.appendChild(t); scroll(); }
    if (!on && t) t.remove();
  }

  function expireOffers(items, latest) {
    for (const m of items) {
      if (m.chosen || m.expired || !m.buttons?.some(b => b.id.startsWith('fund:'))) continue;
      if (m === latest && m.buttons.every(b => /:v[0-9]+$/.test(b.id))) continue;
      m.expired = true;
      if ($('m-' + m.id)) render(m);
    }
  }
  function showReplies(replies, trace, request) {
    if (replies.some(r => ['choose_scheme','scheme_chosen'].includes(r.kind))) {
      for (const m of hist) if (!m.expired && m.buttons?.some(b => b.id.startsWith('scheme:'))) {
        m.expired = true; render(m);
      }
    }
    if (replies.some(r => ['scan_review','document','retake','doc_busy'].includes(r.kind))) {
      for (const old of hist) if (old.kind === 'scan_review' && !old.chosen && !old.expired) {
        old.expired = true; render(old);
      }
    }
    if (replies.some(r => ['funding_options','loan_terms','funding_chosen','loan_pending','receipt','need_cost','cost'].includes(r.kind))) {
      expireOffers(hist);
    }
    replies.forEach((r, i) => {
      const m = { dir: 'in', kind: r.kind, text: r.text, buttons: r.buttons, data: r.data };
      if (request?.kind === 'audio' && !r.data?.hindi_alternative && !request.retryId && ['voice_preview','voice_failed'].includes(r.kind)) {
        m.voiceSource=request.qid;
        m.retryProfile = request.profile === 'hindi' || (request.profile === 'auto' && lang==='hi') ? 'codemix' : 'hindi';
      }
      if (r.type === 'audio') { m.audio = r.url; m.kind = 'audio'; }
      if (i === replies.length - 1 && trace) m.trace = trace;
      if (r.data?.heard && !r.data.hindi_alternative) add({dir:'in', kind:'transcript', text:(lang === 'hi' ? 'Maine suna: ' : 'I heard: ') + r.data.heard});
      if (r.kind === 'voice_preview' && r.data?.heard) {
        if (r.data.hindi_alternative) {
          m.text=lang==='hi'?'Gaon, tehsil aur number jaanchein. Ek jawab chunein, phir sudhaar kar bhejein.':
            'Check village, tehsil and numbers. Tap a version to edit before sending.';
          add(m); return;
        }
        const previous = request?.retryId && hist.find(x => x.id===request.retryId);
        if (!text.value.trim() || (previous && text.dataset.voiceDraft && text.value === previous.data?.heard)) {
          text.value = r.data.heard; text.dataset.voiceDraft = "1";
          text.style.height='auto'; text.style.height=Math.min(110,text.scrollHeight)+'px';
          setAction();
          text.focus();
        } else {
          m.text = lang === 'hi' ? 'Aapka draft surakshit hai. Sune hue shabd copy karke bhejein.' :
            'Your draft is unchanged. Copy the transcript above to use it.';
        }
      }
      add(m);
      if (m.kind==='scan_review') setTimeout(() => {
        if (hist.includes(m) && !m.chosen) update(m.id,{expired:true});
      },300000);
      if (r.data && r.data.action === 'submit_scheme_application' && ['approval_request','receipt'].includes(r.kind)) {
        window.dispatchEvent(new CustomEvent('gs-reply', {detail: r.kind === 'receipt' ? 'application_sent' : 'application_ready'}));
      }
      window.dispatchEvent(new CustomEvent('gs-reply', { detail: r.kind }));  // the demo guide ticks its steps
    });
  }

  /* ---------- sending with offline queue ---------- */
  function enqueue(item, bubble) {
    const m = add(Object.assign({ dir: 'out', status: navigator.onLine ? 'sent' : 'pending' }, bubble));
    queue.push(Object.assign({ qid: m.id, msg_id: uid() }, item)); save();
    if (!navigator.onLine) toast(ui('offlineQ'));
    flush();
  }

  async function dataUrlToBlob(u) { return (await fetch(u)).blob(); }

  let retryMs = 4000, retryTimer = null;
  function retryLater(ms) {  // 4 s, 8 s, 16 s … up to a minute
    clearTimeout(retryTimer);
    const wait = ms || retryMs; retryMs = Math.min(60000, retryMs * 2);
    const sec=Math.ceil(wait/1000);
    $('status').textContent = queue[0]?.retryAt ?
      (lang==='hi' ? 'Sandesh surakshit · '+sec+'s baad phir koshish' : 'Queued · retry in '+sec+'s') : ui('reconnect');
    $('status').className = 'off';
    retryTimer = setTimeout(() => { retryTimer = null; flush(); }, wait);
  }

  async function flush() {
    if (flushing || !navigator.onLine || !queue.length || retryTimer) return;
    const delay = (queue[0].retryAt || 0) - Date.now();
    if (delay > 0) {retryLater(Math.min(delay,60000));return;}
    flushing = true;
    try {
      while (queue.length && navigator.onLine) {
        const q = queue[0], sendingSid = sid;
        update(q.qid, { status: 'sent' });
        typing(true);
        let res;
        const feedback = setTimeout(() => {
          if (sid !== sendingSid || queue[0] !== q) return;
          $('status').textContent = lang === 'hi' ? 'Kaam jaari hai… dobara na bhejein' :
            (q.kind === 'image' ? 'Reading document…' : q.kind === 'audio' ? 'Listening to voice note…' : 'Still working… no need to resend');
        }, 2400);
        const slow = setTimeout(() => {
          if (q.kind==='image' && sid===sendingSid && queue[0]===q && navigator.onLine) {
            $('status').textContent=lang==='hi'?'Kagaz padh rahe hain · dobara na bhejein':'Reading photo · no need to resend';
            return;
          }
          if (sid === sendingSid && queue[0] === q && navigator.onLine)
            $('status').textContent = lang === 'hi' ? 'Jawab ka intezar hai · dobara na bhejein' : 'Waiting for server · message queued';
        }, 9000);
        try {
          if (q.file) {
            const fd = new FormData();
            if (q.kind === 'audio') {
              fd.append('preview', '1');
              fd.append('voice_profile', q.profile || 'auto');
              fd.append('denoise', q.denoise || '0');
            }
            fd.append('msg_id', q.msg_id); fd.append('kind', q.kind);
            const blob=await dataUrlToBlob(q.file);
            const ext={'image/png':'png','image/webp':'webp'}[blob.type] || 'jpg';
            fd.append('file',blob,q.kind === 'audio' ? 'voice.wav' : 'photo.'+ext);
            res = await fetch('/api/channel/inbound', { method: 'POST', headers: { 'X-Session-Id': sendingSid }, body: fd });
          } else {
            res = await fetch('/api/channel/inbound', { method: 'POST', headers: { 'X-Session-Id': sid, 'Content-Type': 'application/json' },
              body: JSON.stringify({ msg_id: q.msg_id, text: q.text, button_id: q.button_id, reviewed_voice: q.reviewed_voice }) });
          }
        } catch (e) {  // network dropped (even if the phone says "online"): keep it queued and try again by itself
          if (sid !== sendingSid) { typing(false); continue; }
          update(q.qid, { status: 'pending' }); typing(false); retryLater(); break;
        } finally {
          clearTimeout(feedback); clearTimeout(slow);
          setStatus();
        }
        typing(false);
        const j = await res.json().catch(() => null);
        if (sid !== sendingSid || queue[0] !== q) continue;
        if (res.status === 429 || res.status >= 500 || (res.ok && !Array.isArray(j?.replies))) {  // not handled yet: stays in the queue, sent again shortly
          update(q.qid, { status: 'pending' });
          toast(res.status === 429 ? ui('busy429') : ui('busy5xx'));
          if (res.status === 429) {
            const seconds=Number(res.headers.get('Retry-After'));
            const wait=(Number.isFinite(seconds)&&seconds>0 ? Math.min(60,seconds) : 30)*1000+200;
            q.retryAt=Date.now()+wait;save();retryLater(wait);
          } else retryLater(0);
          break;
        }
        queue.shift(); save(); retryMs = 4000; setStatus();
        update(q.qid, { status: res.ok ? 'read' : 'failed' });
        if (!res.ok && !(j?.replies || []).length) {
          toast(res.status === 422 && q.kind === 'audio' ? 'Check microphone settings and provider.' : res.status === 413 ? ui('tooBig') : ui('notSent'));
        }
        if (j?.replies?.some(r => r.kind === 'erased')) newCase();
        showReplies(j?.replies || [], j?.trace, q);
      }
    } finally { flushing = false; typing(false); }
  }

  function sendDraft() {
    const value = text.value.trim();
    if (value) enqueue({text: value, reviewed_voice: text.dataset.voiceDraft === '1'}, {text: value});
    delete text.dataset.voiceDraft;
    text.value = ''; setAction(); text.style.height = 'auto';
  }
  function sendText(t) { t = t.trim(); if (!t) return; enqueue({ text: t }, { text: t }); }
  function sendButton(id, title) {
    if (id === 'lang:en' || id === 'lang:hi') setLang(id.slice(5));
    enqueue({ button_id: id }, { text: title });
  }

  /* ---------- language switch (English / Hindi): the chips, labels and the bot's replies follow it ---------- */
  function setLang(l) {
    lang = l === 'hi' ? 'hi' : 'en';
    localStorage.setItem('gs_lang', lang);
    document.documentElement.lang = lang === 'hi' ? 'hi' : 'en';
    const t = ui('chips');
    [...$('chips').querySelectorAll('button span')].forEach((b, i) => { b.textContent = t[i]; });
    $('chips').querySelector('[data-send]').dataset.send = ui('sendStatus');
    $('chips').querySelectorAll('[data-send]')[1].dataset.send = ui('sendCost');
    $('text').placeholder = t[4];
    const mic = document.querySelector('a[role="menuitem"][href="/mic-check"]');
    mic.lastChild.textContent = lang==='hi'?'माइक जाँचें':'Microphone check';
    $('btnScript').textContent = ui('langBtn');
    $('btnScript').title = ui('langTitle'); $('btnScript').setAttribute('aria-label', ui('langTitle'));
    setStatus();
  }
  setLang(lang);

  /* ---------- photos (compressed for slow networks) ---------- */
  async function compress(file) {
    try {
      // Preserve small originals (including WebP and PNG) and avoid JPEG re-encoding.
      if (file.size <= 300000 && ['image/jpeg','image/png','image/webp'].includes(file.type)) {
        const source = await createImageBitmap(file);
        const small = Math.max(source.width,source.height)<=1600;
        source.close();
        if (small) return await new Promise((ok,fail)=>{
          const reader=new FileReader(); reader.onload=()=>ok(reader.result);
          reader.onerror=()=>fail(reader.error); reader.readAsDataURL(file);
        });
      }
      const bmp = await createImageBitmap(file);
      const k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
      const c = document.createElement('canvas'); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
      c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
      bmp.close(); return c.toDataURL('image/jpeg', 0.82);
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
    if (text.value.trim() || rec || holding) return;
    e.preventDefault();
    if (action.setPointerCapture && e.pointerId != null) action.setPointerCapture(e.pointerId);
    const recordingSid = sid;
    startX = e.clientX || 0; holding = true;
    try {
      rec = await window.VaaniVoice.start({ maxSeconds: 29, onTick: (s) => { $('recsec').textContent = s; },
        onLevel: (l) => { $('lvl').style.width = Math.round(l * 100) + '%'; } });
    } catch (err) { toast(ui('noMic')); rec = null; holding = false; return; }
    if (!holding || recordingSid !== sid) {
      rec.result.catch(() => {});
      rec.cancel(); rec = null; holding = false; toast(ui('hold')); return;
    }
    const active = rec;
    action.classList.add('rec'); $('bar').classList.add('hidden'); $('recbar').classList.add('on'); $('recsec').textContent = '0';
    rec.result.then(async (r) => {
      const url = await blobToDataUrl(r.wav);
      if (sid === recordingSid) {
        if (r.warning) toast(r.warning);
        enqueue({kind:'audio', file:url, profile:localStorage.getItem('gs_voice_profile') || 'auto',
                 denoise:localStorage.getItem('gs_noise') || '0'}, {audio:url});
      }
    }).catch((err) => { if (err.message !== 'cancelled') toast(ui('short')); })
      .finally(() => { if (rec === active) recEnd(false); });
  }
  function recEnd(cancel) {
    holding = false;
    action.classList.remove('rec'); $('bar').classList.remove('hidden'); $('recbar').classList.remove('on');
    if (!rec) return; const r = rec; rec = null; cancel ? r.cancel() : r.stop();
  }
  action.addEventListener('pointerdown', (e) => { if (!text.value.trim()) recStart(e); });
  action.addEventListener('pointerup', (e) => {
    if (text.value.trim()) { sendDraft(); return; }
    recEnd(startX - (e.clientX || 0) > 80);
  });
  action.addEventListener('pointercancel', () => recEnd(true));
  window.addEventListener('blur', () => { if (holding) recEnd(true); });
  action.addEventListener('pointerleave', e => { if (holding && !action.hasPointerCapture(e.pointerId)) recEnd(true); });
  // Keyboard (Enter / Space on the focused button) fires a click with no pointer: send the typed text.
  action.addEventListener('click', (e) => {
    if (e.detail !== 0) return;  // mouse / touch already handled by pointerup
    if (text.value.trim()) { sendDraft(); }
    else toast(ui('voiceKb'));
  });
  const ICON = (n) => `<svg class="i i-lg" aria-hidden="true"><use href="/static/icons.svg#${n}"/></svg>`;
  function setAction() {
    if (!text.value) text.style.height = '';
    const typed = !!text.value.trim();
    if (action.dataset.mode !== (typed ? 'send' : 'mic')) { action.dataset.mode = typed ? 'send' : 'mic'; action.innerHTML = ICON(typed ? 'send' : 'mic'); }
    action.setAttribute('aria-label', lang === 'hi' ? (typed ? 'Bhejein' : 'Voice note (dabaa kar rakhein)') : (typed ? 'Send' : 'Voice note (press and hold)'));
  }
  text.addEventListener('input', () => { if (!text.value.trim()) delete text.dataset.voiceDraft; setAction(); text.style.height = 'auto'; text.style.height = Math.min(110, text.scrollHeight) + 'px'; });
  text.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendDraft(); } });

  /* ---------- read aloud (browser voice; Gnani Timbre audio comes as an audio reply when live) ---------- */
  function say(t) {
    if (!('speechSynthesis' in window)) { toast(ui('noTts')); return; }
    const clean = String(t).replace(/[*_]/g, '').replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, '').replace(/https?:\/\/\S+/g, '');
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(clean); u.lang = lang === 'hi' ? 'hi-IN' : 'en-IN'; u.rate = 0.95;
    const v = speechSynthesis.getVoices().find((x) => x.lang && x.lang.toLowerCase().startsWith(lang)); if (v) u.voice = v;
    speechSynthesis.speak(u);
  }

  async function familyQR(button) {
    const session = sid, box = button.nextElementSibling, hi = lang === 'hi';
    button.disabled = true;
    box.textContent = hi ? 'QR ban raha hai…' : 'Preparing QR…';
    try {
      const response = await fetch('/api/channel/passport', {
        method:'POST', headers:{'X-Session-Id':session}, cache:'no-store'
      });
      if (!response.ok) throw Error();
      const r = await response.json();
      if (session !== sid || !box.isConnected) return;
      const url = new URL(r.short_url);
      if (!['http:', 'https:'].includes(url.protocol)) throw Error();
      const img = new Image();
      img.alt = 'Housing Readiness Passport QR';
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(r.qr_svg.replace(/^<svg(?![^>]*xmlns=)/,'<svg xmlns="http://www.w3.org/2000/svg"'));
      img.style = 'width:210px;max-width:100%;display:block;background:white';
      const open = document.createElement('a'), download = document.createElement('a');
      open.href = url.href; open.target = '_blank'; open.rel = 'noopener noreferrer';
      open.textContent = hi ? 'Jaanchein' : 'Verify';
      download.href = img.src; download.download = 'GharSetu-v'+r.case_version+'.svg';
      download.textContent = hi ? 'QR save karein' : 'Save QR';
      const share = document.createElement('button');
      share.className = 'speak'; share.textContent = hi ? 'Share karein' : 'Share link';
      share.onclick = async () => {
        try {
          if (navigator.share) return await navigator.share({url:url.href});
          await navigator.clipboard.writeText(url.href);
          toast(hi ? 'Link copy hua' : 'Link copied');
        } catch (err) { if (err.name !== 'AbortError') window.prompt('Copy link', url.href); }
      };
      box.replaceChildren('v'+r.case_version+' · '+(hi ? 'Link wala koi bhi passport dekh sakta hai. Sirf bharosemand logon ko dein.' :
        'Anyone with this link can view the signed snapshot. Share only with trusted people.'),img,open,' · ',download,' ',share);
      box.scrollIntoView({block:'nearest'});
    } catch {
      box.textContent = hi ? 'Case aur sahmati jaanch kar phir koshish karein.' : 'Check your case and consent, then retry.';
    } finally { button.disabled = false; }
  }

  /* ---------- clicks ---------- */
  log.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.hasAttribute('data-family-qr')) { familyQR(b); return; }
    if (b.dataset.say !== undefined) { say(b.dataset.say || b.closest('.msg').innerText); return; }
    if (b.dataset.pick) {
      const row=hist.find(x=>x.id===b.dataset.source);
      if (!row?.data?.hindi_alternative) return;
      if (text.value.trim() && ![row.data.heard,row.data.hindi_alternative].includes(text.value)) {
        toast(lang==='hi'?'Pehle draft bhejein ya hataein':'Send or clear your draft first'); return;
      }
      text.value=row.data[b.dataset.pick];text.dataset.voiceDraft='1';
      text.dispatchEvent(new Event('input'));text.focus();return;
    }
    if (b.dataset.retryVoice) {
      const m=hist.find(x => x.id===b.dataset.retryVoice);
      const original=hist.find(x => x.id===m?.voiceSource);
      if (!original?.audio || m.retried) {toast(lang==='hi'?'Dobara record karein':'Record the phrase again');return;}
      update(m.id,{retried:true});
      enqueue({kind:'audio', file:original.audio, profile:m.retryProfile, denoise:localStorage.getItem('gs_noise') || '0', retryId:m.id},
        {text:b.textContent});
      return;
    }
    if (b.dataset.bid) {
      const m = hist.find((x) => x.id === b.dataset.mid);
      if (!m || m.chosen || m.expired) return;
      if (m.kind==='scan_review' && Date.now()-m.ts>=300000) {
        update(m.id,{expired:true}); toast(lang==='hi'?'Photo dobara bhejein':'Photo check expired. Please resend.'); return;
      }
      if (m) update(m.id, { chosen: b.dataset.bid });
      if (b.dataset.bid === '__start') { if (lang === 'hi') sendButton('lang:hi', 'हिंदी / Hindi'); else sendText('hello'); } else sendButton(b.dataset.bid, b.dataset.title);
    }
  });
  $('chips').addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.send === ui('sendStatus')) {
      if (queue.some(item => item.button_id === 'status')) {
        toast(lang === 'hi' ? 'Sthiti ki jaanch jaari hai…' : 'Status check already queued…');
        return;
      }
      sendButton('status', ui('chips')[0]);
    } else if (b.dataset.send === ui('sendCost')) sendButton('cost:start', ui('chips')[2]);
    else if (b.dataset.send) sendText(b.dataset.send);
    else if (b.dataset.docs) $('file').click();
    else if (b.dataset.speak) {
      const last = [...hist].reverse().find((m) => m.dir === 'in' && m.text);
      if (last) say((lang === 'hi' && last.data && last.data.tts_hi) || last.text);
    }
  });
  $('btnScript').addEventListener('click', () => {
    const next = lang === 'hi' ? 'en' : 'hi';
    sendButton('lang:' + next, next === 'hi' ? 'हिंदी / Hindi' : 'English');
  });
  $('btnTrace').addEventListener('click', () => {
    closeMenu();
    showTrace = !showTrace; localStorage.setItem(LS.trace, showTrace ? '1' : '0');
    toast(showTrace ? ui('traceOn') : ui('traceOff')); redraw();
  });
  function newCase() { localStorage.removeItem('gs_story'); localStorage.removeItem('gs_seen_' + sid);
    delete text.dataset.voiceDraft; text.value = ""; setAction();
    clearTimeout(retryTimer);retryTimer=null;retryMs=4000;
    window.dispatchEvent(new Event('gs-new-case')); sid = uid(); localStorage.setItem(LS.sid, sid); hist = []; queue = []; save(); redraw(); }
  $('btnNew').addEventListener('click', () => {
    closeMenu();
    if (confirm(ui('newCase'))) newCase();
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
    s.textContent = navigator.onLine ? ui('online') : ui('offline');
    s.className = navigator.onLine ? '' : 'off';
  }
  window.addEventListener('online', () => { setStatus(); queue.forEach((q) => update(q.qid, { status: 'sent' })); flush(); });
  window.addEventListener('offline', setStatus);
  let polling = false, pollAgain = false;
  async function poll() {
    if (!navigator.onLine || document.hidden || !hist.length) return;
    if (polling) { pollAgain = true; return; }
    polling = true;
    const originalSid = sid;
    try {
      const seenKey = 'gs_seen_' + sid, seen = Number(localStorage.getItem(seenKey) || 0);
      const r = await fetch('/api/channel/poll?after=' + seen, { headers: { 'X-Session-Id': sid } });
      const j = await r.json();
      if (sid !== originalSid || localStorage.getItem(LS.sid) !== originalSid) return;
      const fresh = (j.replies || []).filter((x) => !x.oid || x.oid > seen);
      if (fresh.length) {
        showReplies(fresh);  // shown first, then "seen": the server keeps them until the next poll says so
        const top = Math.max(seen, ...fresh.map((x) => x.oid || 0));
        localStorage.setItem(seenKey, String(top));
      }
    } catch (e) { /* next round */ } finally {
      polling = false;
      if (pollAgain) { pollAgain = false; poll(); }
    }
  }
  // Stop keeping an abandoned demo awake. Resume immediately on interaction.
  let lastActivity=Date.now();
  function resumePoll() {
    const idle=Date.now()-lastActivity>180000;
    lastActivity=Date.now();
    if (idle) poll();
  }
  for (const event of ['pointerdown','keydown','focus']) window.addEventListener(event,resumePoll);
  setInterval(()=>{if (Date.now()-lastActivity<=180000) poll();},10000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { lastActivity=Date.now();poll(); } });
  window.addEventListener('online', poll);
  window.addEventListener('storage', e => { if (e.key === LS.sid && e.newValue !== sid) location.reload(); });

  function redraw() {
    log.innerHTML = ''; lastDay = null;
    if (!hist.length) {
      add({ dir: 'in', kind: 'intro', text: ui('intro'), buttons: [{ id: '__start', title: ui('start') }] });
      return;
    }
    const latestScan = [...hist].reverse().find(m => ['scan_review','document','retake','doc_busy'].includes(m.kind));
    for (const m of hist) if (m.kind==='scan_review' && (m!==latestScan || Date.now()-m.ts>=300000)) m.expired=true;
    const latest = [...hist].reverse().find(m => ['funding_options','loan_terms','funding_chosen','loan_pending','receipt','need_cost','cost'].includes(m.kind));
    expireOffers(hist, latest);
    hist.forEach((m) => {
      if (m.kind === 'intro') {
        m.text = ui('intro');
        if (m.buttons?.[0]?.id === '__start') m.buttons[0].title = ui('start');
      }
      divider(m); render(m);
    }); scroll();
  }
  /* hooks for the role phones (roles.js) */
  async function sendImageUrl(url) {
    const response = await fetch(url); if (!response.ok) throw new Error('sample unavailable');
    const blob = await response.blob();
    const data = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(blob); });
    enqueue({ kind: 'image', file: data }, { img: data });
  }
  window.GSChat = { poll, newCase, sendImageUrl, sendText, toast, scroll };

  setStatus(); redraw(); setAction(); flush();
  // offline shell: next time the chat opens even without network (messages wait in the queue)
  if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
