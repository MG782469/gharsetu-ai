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
      chips: ['Read aloud', 'My status', 'Documents', 'House cost', 'Type a message'], sendStatus: 'my status', sendCost: 'house cost',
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
      chips: ['Sunao', 'Mera status', 'Kagaz', 'Ghar ka kharcha', 'Message likhein'], sendStatus: 'mera status', sendCost: 'ghar ka kharcha',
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

  function schemeList(m) {
    const hi=lang==='hi', cards=m.data.cards;
    const tr=(en,h)=>hi?h:en;
    const closed=m.expired || m.chosen;
    const pick=(key,title,ok=true)=>{
      const id='scheme:'+key, chosen=m.chosen===id;
      return `<button type="button" data-mid="${esc(m.id)}" data-bid="${esc(id)}" data-title="${esc(title)}" ${closed||!ok?'disabled':''}>${chosen?'✓ ':''}${key==='SELF'?esc(title):chosen?tr('Selected','Chuni gayi'):tr('Select','Chunein')}</button>`;
    };
    const self=tr('No Yojna Selected','Bina yojana');
    return `<section class="scheme-list"><strong>${tr('Housing schemes','Awas yojanaein')}</strong>
      <p>${tr('Choose one option. Benefits cannot be combined in this plan.','Ek vikalp chunein. Is plan mein do yojanaon ki madad nahi jodi jaati.')}</p>
      <div class="self-choice">${pick('SELF',self)}<small>${tr('Continue with ₹0 scheme assistance','Yojana se ₹0 maankar aage badhein')}</small></div>
      ${cards.map((c,i)=>`<article class="scheme-item">
        <small>${esc(c.region)} · ${esc(c.status)}</small>
        <strong>${esc(c.name)}${m.data.current===c.key?tr(' (current)',' (abhi chuni hai)'):''}</strong>
        <p>${esc(c.fit)}</p><b>${esc(c.benefit)}</b>
        <p>${esc(c.office)}</p>
        ${c.pending?`<details><summary>${tr('Checks pending','Jaanch baaki')}</summary>${esc(c.pending)}</details>`:''}
        <div class="scheme-actions">${pick(c.key,c.name,c.selectable)}
        <button type="button" data-compare="${i}" data-mid="${esc(m.id)}" aria-expanded="false">${tr('Compare','Tulna')}</button></div>
        <div class="comparison" hidden></div></article>`).join('')}
      <small>${esc(m.data.authority)}</small></section>`;
  }

  function revealInChat(el) {
    if (!el) return;
    if (!log.hidden) log.closest('.app').scrollIntoView({block:'nearest',behavior:'instant'});
    log.scrollTop+=el.getBoundingClientRect().top-log.getBoundingClientRect().top-8;
  }

  function compareCards(button,other) {
    const m=hist.find(x=>x.id===button.dataset.mid);
    if (!m?.data?.cards) return;
    const cards=m.data.cards, i=Number(button.dataset.compare);
    const panel=button.parentElement.nextElementSibling;
    if (other===undefined && !panel.hidden) {
      panel.hidden=true; button.setAttribute('aria-expanded','false'); revealInChat(button.closest('article')); return;
    }
    const hi=lang==='hi', a=cards[i], b=cards[other] || cards.find(c=>c!==a);
    const rows=[['status','Status','Sthiti'],['benefit','Benefit','Madad'],['fit','Who it fits','Kiske liye'],['office','Contact','Daftar']];
    panel.hidden=false; button.setAttribute('aria-expanded','true');
    panel.innerHTML=`<label>${hi?'Tulna karein':'Compare with'}<select data-compare-with>
      ${cards.map((c,j)=>j===i?'':`<option value="${j}" ${c===b?'selected':''}>${esc(c.name)}</option>`).join('')}</select></label>
      <table><thead><tr><th>${esc(a.name)}</th><th>${esc(b.name)}</th></tr></thead><tbody>
      ${rows.map(([key,en,h])=>`<tr><th colspan="2">${hi?h:en}</th></tr><tr><td>${esc(a[key])}</td><td>${esc(b[key])}</td></tr>`).join('')}
      </tbody></table>`;
    if (other===undefined) revealInChat(panel.previousElementSibling);
    else panel.querySelector('select').focus({preventScroll:true});
  }
  log.addEventListener('change',e=>{
    if (e.target.matches('[data-compare-with]')) compareCards(e.target.closest('article').querySelector('[data-compare]'),Number(e.target.value));
  });

  function checkFields(m) {
    const checks=m.data?.checks;
    if (!Array.isArray(checks) || m.expired || m.chosen) return '';
    const hi=lang==='hi';
    const rows=checks.map(({kind,label})=>{
      const options=kind==='yn' ? [[1,hi?'Haan':'Yes'],[0,hi?'Nahi':'No']] :
        kind==='house_condition' ? [[1,'Kutcha'],[2,hi?'Pakki chhat':'Pucca roof'],[3,hi?'Pakki deewar':'Pucca walls']] : null;
      const control=options ?
        `<select name="check" required><option value="">—</option>${options.map(([v,t])=>`<option value="${v}">${t}</option>`).join('')}</select>` :
        `<input name="check" type="number" required min="0" max="${kind==='land'?100:20}" step="${kind==='land'?'0.001':1}" inputmode="decimal">`;
      return `<label>${esc(label)}${control}</label>`;
    });
    return `<details class="check-list"><summary>${hi?'Saare sawaal saath bharein':'Answer together'} (${checks.length})</summary><form class="estimate-input grouped-checks" data-version="${esc(String(m.data.check_version))}">${rows.join('')}<button type="submit">${hi?'Jawab jaanchein':'Review answers'}</button></form></details>`;
  }

  function estimateFields(m) {
    const fields=m.data?.estimate_missing;
    if (!Array.isArray(fields) || fields.length<2 || m.expired || m.chosen) return '';
    const hi=lang==='hi';
    const options=(items)=>'<option value="">—</option>'+items.map(([v,t])=>`<option value="${v}">${t}</option>`).join('');
    const controls={
      pincode:[hi?'PIN code':'PIN code','<input name="pin" required inputmode="numeric" maxlength="6" pattern="[1-9][0-9]{5}" placeholder="6 digits">'],
      place_kind:[hi?'Jagah':'Site type',`<select name="kind" required>${options([['village',hi?'Gaon':'Village'],['town',hi?'Kasba':'Town'],['city',hi?'Shehar':'City']])}</select>`],
      floor_sqft:[hi?'Har manzil (sq ft)':'Sq ft per floor','<input name="area" type="number" min="100" max="10000" required inputmode="numeric" placeholder="100–10000">'],
      desired_floors:[hi?'Manzilein (ground samet)':'Floors incl. ground',`<select name="floors" required>${options([1,2,3,4,5].map(n=>[n,n]))}</select>`]
    };
    return `<form class="estimate-input">${fields.filter(f=>Object.hasOwn(controls,f)).map(f=>
      `<label>${controls[f][0]}${controls[f][1]}</label>`).join('')}<button type="submit">${hi?'Saath bhejein':'Send details'}</button></form>`;
  }
  log.addEventListener('submit',e=>{
    if (!e.target.matches('.estimate-input')) return;
    e.preventDefault();
    const f=e.target;
    if (f.querySelector('button').disabled) return;
    const values=new FormData(f);
    if (f.matches('.grouped-checks')) {
      f.querySelector('button').disabled=true;
      sendButton('factset:'+f.dataset.version+':'+values.getAll('check').join(','),lang==='hi'?'Jawab jaanchein':'Review my answers');
      return;
    }
    const parts=[values.has('pin')?'PIN '+values.get('pin'):'',values.get('kind'),
      values.has('area')?values.get('area')+' sq ft per floor':'',values.has('floors')?values.get('floors')+' floors':''];
    f.querySelector('button').disabled=true;
    sendText(parts.filter(Boolean).join(', '));
  });

  function body(m) {
    if (m.kind==='choose_scheme' && m.data?.cards) return schemeList(m);
    const d = m.data || {};
    if (m.img) return `<img class="photo" src="${m.img}" alt="photo">` + (m.text ? `<div>${fmt(m.text)}</div>` : '');
    if (m.audio) return `<audio controls preload="none" data-note="${esc(m.id)}" src="${esc(m.audio)}"></audio>`;
    if (m.localVoice) return `<button type="button" class="reply-play" data-reply-play="${esc(m.id)}" aria-pressed="false">${lang==='hi'?'▶ Sunao':'▶ Play reply'}</button>`;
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
        <button class="speak" data-say="${esc(m.readout || (lang === 'hi' ? d.tts_hi || m.text : m.text))}">${ui('readAloud')}</button>`;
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
    if (m.dir === 'in' && ['scheme','scheme_options','scheme_chosen','scheme_info','case_answer','funding_chosen','funding_options','cost','invalid_budget','edit_preview','plan_changed','loan_pending','process','checks_pending','loan_terms'].includes(m.kind)) {
      const names = [...new Set([...(m.data?.citations||[]).map(c=>c.title),m.data?.scheme_name,'PMAY-G','PMAY-U 2.0 BLC','Abua Awas Yojana','PM-JANMAN housing','AAY'].filter(Boolean))];
      const terms = names.sort((a,b)=>b.length-a.length).map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|');
      const pattern = new RegExp('('+terms+'|₹[0-9,]+(?:\\.\\d+)?(?: lakh)?|[0-9]+%|Family labour|remaining gap|Kul mazdoori ki bachat|Estimated labour saving|Missing documents|Important|Invalid input)','gi');
      const body = String(m.text||'').replace(/^\s*(?:Source|Srot|स्रोत):\s*https?:\/\/\S+\s*$/gim,'').trim();
      return body.split('\n').map((line,i)=>{
        const formatted = line.split(/(https?:\/\/[^\s]+)/g).map(part =>
          /^https?:\/\//.test(part) ? fmt(part) : esc(part).replace(pattern,'<strong>$1</strong>')).join('');
        const heading = line.startsWith('📋') || (!i && ['scheme_info','scheme_options','invalid_budget','edit_preview','plan_changed','scheme_chosen'].includes(m.kind));
        return heading ? '<strong>'+formatted+'</strong>' : formatted;
      }).join('\n');
    }
    const cls = m.kind === 'approval_request'  ? 'approval' : m.kind === 'blocker' ? 'blocker' : m.kind === 'role_update' ? 'role_update' : '';
    return cls ? `<div class="${cls}">${fmt(m.text)}</div>` : fmt(m.text);
  }

  function render(m) {
    let row = document.getElementById('m-' + m.id);
    const fresh = !row;
    if (fresh) { row = document.createElement('div'); row.id = 'm-' + m.id; row.className = 'row ' + m.dir; }
    let btns = '';
    if (m.buttons && m.buttons.length && !m.data?.cards) {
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
      const label = lang==='hi'?'Dobara pehchano':'Retry transcription';
      btns += '<div class="btns"><button data-retry-voice="'+esc(m.id)+'">'+
        label+'</button></div>';
    }
    const card = ['passport', 'funding'].includes(m.kind) && m.data ? ' card' : '';
    row.innerHTML = `<div class="msg${card}">${body(m)}${checkFields(m)}${estimateFields(m)}${btns}<div class="meta">${m.time || ''} ${tick(m)}</div></div>`;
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
    if (replies.some(r=>r.kind==='question' || ['readback','plan_changed','scheme_chosen','approval_request','choose_scheme'].includes(r.kind))) {
      for (const m of hist) if (m.data?.checks && !m.expired) {
        m.expired=true; render(m);
      }
    }
    if (replies.some(r=>r.data?.estimate_missing || ['cost','plan_changed','scheme_chosen','choose_scheme'].includes(r.kind))) {
      for (const m of hist) if (m.data?.estimate_missing && !m.expired) {
        m.expired=true; render(m);
      }
    }
    if (replies.some(r => ['plan_changed','invalid_budget','readback','edit_preview'].includes(r.kind))) {
      for (const old of hist) {
        if (old.expired || old.chosen) continue;
        const changed = replies.some(r=>r.kind==='plan_changed');
        if ((changed && ['approval_request','readback','choose_scheme','scheme_options','question','edit_preview','private_ready'].includes(old.kind)) ||
            (old.kind==='readback' && replies.some(r=>['readback','invalid_budget'].includes(r.kind))) ||
            (old.kind==='edit_preview' && replies.some(r=>r.kind==='edit_preview'))) {
          old.expired=true; render(old);
        }
      }
    }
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
    if (replies.some(r => ['funding_options','loan_terms','funding_chosen','loan_pending','receipt','need_cost','cost','plan_changed','scheme_chosen'].includes(r.kind))) {
      expireOffers(hist);
    }
    // Consolidate the text-only screening summary and selections into one interactive message.
    const deck=replies.find(r=>r.kind==='choose_scheme' && r.data?.cards);
    if (deck) {
      const summary=replies.find(r=>r.kind==='scheme');
      if (summary?.readout) Object.assign(deck,{readout:summary.readout,readout_lang:summary.readout_lang});
      replies=replies.filter(r=>r.kind!=='scheme');
    }
    const turn = uid();
    replies.forEach((r, i) => {
      const m = { dir: 'in', turn, readRef:request?.msg_id, readout:r.readout, readLang:r.readout_lang, kind: r.kind, text: r.text, buttons: r.buttons, data: r.data };
      if (request?.kind === 'audio' && !r.data?.hindi_alternative && !request.retryId && ['voice_preview','voice_failed'].includes(r.kind)) {
        m.voiceSource=request.qid;
        m.retryProfile = request.profile === 'hindi' || (request.profile === 'auto' && lang==='hi') ? 'codemix' : 'hindi';
      }
      if (r.type === 'audio') { m.audio = r.url; m.kind = 'audio'; }
      if (i === replies.length - 1 && trace) m.trace = trace;
      if (r.kind !== 'voice_preview' && r.data?.heard && !r.data.hindi_alternative) add({dir:'in', kind:'transcript', text:(lang === 'hi' ? 'Maine suna: ' : 'I heard: ') + r.data.heard});
      if (r.kind === 'voice_preview' && r.data?.heard) {
        if (r.data.hindi_alternative) {
          m.text=lang==='hi'?'Gaon, tehsil aur number jaanchein. Ek jawab chunein, phir sudhaar kar bhejein.':
            'Check village, tehsil and numbers. Tap a version to edit before sending.';
          add(m); return;
        }
        m.text=(lang==='hi'?'Maine suna: ':'I heard: ')+r.data.heard;
        const previous = request?.retryId && hist.find(x => x.id===request.retryId);
        if (!text.value.trim() || (previous && text.dataset.voiceDraft && text.value === previous.data?.heard)) {
          text.value = r.data.heard; text.dataset.voiceDraft = "1";
          text.style.height='auto'; text.style.height=Math.min(110,text.scrollHeight)+'px';
          setAction();
          text.focus();
        } else {
          m.text = lang === 'hi' ? 'Draft nahi badla. Maine suna: '+r.data.heard :
            'Draft unchanged. I heard: '+r.data.heard;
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
    const group=hist.filter(m=>m.turn===turn);
    const readable=request && !replies.some(r=>['erased','voice_preview','scan_review','rate_limited','voice_failed','consent'].includes(r.kind));
    const main=readable && primaryReply(group);
    let note=group.find(m=>m.kind==='audio' && m.audio);
    if (main && request.reviewed_voice && !note) note=add({dir:'in',kind:'audio',localVoice:true,turn});
    if (deck) {
      const card=group.find(m=>m.data?.cards);
      revealInChat(document.getElementById('m-'+card.id));
    }
    // Speak only the latest foreground turn initiated on this phone. Never replay
    // history, background polls, a transcript preview, or an older queued request.
    if (autoRead && main && request.qid===liveReply && !queue.length && !document.hidden && !log.hidden &&
        !reading && !rec && !holding && ![...log.querySelectorAll('audio')].some(el=>!el.paused)) {
      readReply(main,note?.audio,note?.id);
    }
  }

  /* ---------- sending with offline queue ---------- */
  let liveReply=null;
  document.addEventListener('visibilitychange',()=>{ if (document.hidden) liveReply=null; });
  function enqueue(item, bubble) {
    stopSpeech();
    const m = add(Object.assign({ dir: 'out', status: navigator.onLine ? 'sent' : 'pending' }, bubble));
    liveReply=(item.reviewed_voice || item.text || item.button_id) && navigator.onLine && !document.hidden && !log.hidden ? m.id : null;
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
        if (q.qid===liveReply) liveReply=null;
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
    if (id === 'lang:en' || id === 'lang:hi') { stopSpeech(); setLang(id.slice(5)); }
    enqueue({ button_id: id }, { text: title });
  }

  /* ---------- language switch (English / Hindi): the chips, labels and the bot's replies follow it ---------- */
  function setLang(l) {
    lang = l === 'hi' ? 'hi' : 'en';
    localStorage.setItem('gs_lang', lang);
    document.documentElement.lang = lang === 'hi' ? 'hi' : 'en';
    const t = ui('chips');
    const labels = lang==='hi' ? ['Yojana badlein','Jagah badlein','Bachat aur nivesh badlein'] :
      ['Change scheme','Change location','Update savings and investment'];
    document.querySelectorAll('[data-plan]').forEach((b,i)=>{ b.textContent=labels[i]; });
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
    stopSpeech();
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

  /* One audio source at a time. Reuse audio from the same bot turn only. */
  const listenButton = $('chips').querySelector('[data-speak]');
  let reading = null;
  let autoRead = localStorage.getItem('gs_auto_read') !== 'off';
  function toggleRead() {
    autoRead = !autoRead;
    localStorage.setItem('gs_auto_read', autoRead ? 'on' : 'off');
    stopSpeech();
    if (autoRead && !queue.length && !rec && !holding && !log.hidden) readLastTurn();
  }
  function busySpeech(active) {
    for (const btn of log.querySelectorAll('[data-reply-play]')) {
      const playing = active && reading?.replyId === btn.dataset.replyPlay;
      btn.setAttribute('aria-pressed',String(playing));
      btn.textContent = playing ? (lang==='hi'?'■ Roko':'■ Stop') : (lang==='hi'?'▶ Sunao':'▶ Play reply');
    }
    listenButton.setAttribute('aria-pressed',String(autoRead));
    listenButton.title = lang==='hi' ? (autoRead?'Har jawab sunana band karein':'Jawab apne aap sunayein') :
      (autoRead?'Turn off automatic read aloud':'Read replies automatically');
    listenButton.querySelector('span').textContent = active && autoRead ? (lang==='hi'?'Roko':'Stop') : ui('chips')[0];
  }
  function stopSpeech() {
    const current = reading;
    reading = null;
    clearTimeout(current?.timer);
    current?.detach?.();
    current?.controller?.abort();
    if (current?.objectUrl) URL.revokeObjectURL(current.objectUrl);
    if (current?.voice) window.speechSynthesis?.cancel();
    if (current?.audio) {
      const a=current.audio;
      a.onended=a.onerror=a.onplaying=a.onwaiting=a.onpause=null;
      a.pause();
      if (!a.isConnected) a.removeAttribute('src');
    }
    log.querySelectorAll('audio').forEach(el => { if (!el.paused) el.pause(); });
    busySpeech(false);
  }
  busySpeech(false);
  log.addEventListener('play', e => {
    if (e.target.tagName !== 'AUDIO') return;
    if (reading && reading.audio!==e.target) {
      const active=reading; reading=null;
      clearTimeout(active.timer); active.detach?.(); active.controller?.abort();
      if (active.objectUrl) URL.revokeObjectURL(active.objectUrl);
      if (active.voice) window.speechSynthesis?.cancel();
      if (active.audio) {
        const a=active.audio;
        a.onended=a.onerror=a.onplaying=a.onwaiting=a.onpause=null;
        a.pause();
      }
      busySpeech(false);
    }
    log.querySelectorAll('audio').forEach(el => { if (el !== e.target) el.pause(); });
  },true);
  window.addEventListener('pagehide',stopSpeech);
  // Some devices report an empty voice list until the first voiceschanged event.
  window.speechSynthesis?.getVoices?.();
  let speechCache=null;
  function say(value, clip, locale=lang, englishFallback='', replyId=null, ref=null) {
    if (reading) { stopSpeech(); return; }
    stopSpeech();
    const clean = String(value || '').replace(/(?:Source:\s*)?https?:\/\/\S+/gi,'')
      .replace(/[*_]|[\u{1F300}-\u{1FAFF}☀-➿]/gu,' ').replace(/\s+/g,' ').trim();
    if (!clean) { toast(lang==='hi'?'Abhi koi jawab nahi':'No reply yet'); return; }
    const state = reading = {replyId};
    busySpeech(true);
    const unavailable = () => {
      if (reading!==state) return;
      // Keep the preference for future replies even when playback is blocked.
      stopSpeech();
      toast(lang==='hi'?'Audio nahi chala. Sunao off karke phir on karein.':'Audio unavailable. Toggle Read aloud off and on to retry.');
    };
    // No arbitrary text is sent. Ask only for a previously returned reply in this session.
    async function remotePart(part) {
      if (reading!==state) return;
      clearTimeout(state.timer);
      try {
        if (speechCache?.ref!==ref || speechCache.sid!==sid) speechCache={sid,ref,parts:[]};
        const cache=speechCache;
        if (!cache.parts[part]) {
          state.controller=new AbortController();
          state.timer=setTimeout(unavailable,55000);
          const res=await fetch('/api/channel/readout',{method:'POST',signal:state.controller.signal,
            headers:{'Content-Type':'application/json','X-Session-Id':sid},body:JSON.stringify({msg_id:ref,part})});
          if (!res.ok || !res.headers.get('content-type')?.startsWith('audio/')) return unavailable();
          const blob=await res.blob();
          if (reading!==state) return;
          cache.count=Number(res.headers.get('X-Speech-Parts'))||1;
          cache.parts[part]=blob;
        }
        clearTimeout(state.timer);
        const url=state.objectUrl=URL.createObjectURL(cache.parts[part]);
        const a=state.audio=new Audio(url);
        a.onplaying=()=>{ if (reading===state) clearTimeout(state.timer); else a.pause(); };
        a.onerror=unavailable;
        a.onended=()=>{
          if (reading!==state || state.audio!==a) return;
          URL.revokeObjectURL(url); state.objectUrl=null;
          if (part+1<cache.count) remotePart(part+1); else stopSpeech();
        };
        state.timer=setTimeout(unavailable,15000);
        await a.play();
      } catch { unavailable(); }
    }
    const fail = () => {
      if (reading!==state || state.remote) return;
      if (!ref) return unavailable();
      state.remote=true;
      if (state.voice) {
        state.voice.onstart=state.voice.onend=state.voice.onerror=null;
        window.speechSynthesis?.cancel();
      }
      remotePart(0);
    };
    const speakLocally = (wait=true) => {
      if (reading!==state) return;
      const synth = window.speechSynthesis;
      if (!synth || !window.SpeechSynthesisUtterance) return fail();
      if (wait && !synth.getVoices().length && synth.addEventListener) {
        const ready = () => {
          synth.removeEventListener('voiceschanged',ready);
          clearTimeout(state.timer);
          speakLocally(false);
        };
        state.detach=()=>synth.removeEventListener("voiceschanged",ready);
        state.timer=setTimeout(ready,700);
        synth.addEventListener('voiceschanged',ready);
        return;
      }
      const voicesAvailable=synth.getVoices();
      if (ref && !englishFallback && !voicesAvailable.some(v=>v.lang?.toLowerCase().split(/[-_]/)[0]===locale)) return fail();
      const useEnglish = englishFallback && voicesAvailable.some(v=>/^en[-_]/i.test(v.lang))
        && !voicesAvailable.some(v=>/^hi(?:[-_]|$)/i.test(v.lang));
      if (useEnglish) {
        locale='en';
        toast('Hindi voice nahi mili. English mein suna rahe hain.');
      }
      const chunks = [];
      let part = '';
      for (const word of (useEnglish ? englishFallback : clean).split(' ')) {
        if (part && (part.length+word.length>145 || (part.length>55 && /[.!?।]$/.test(part)))) {
          chunks.push(part); part='';
        }
        part += (part?' ':'') + word;
      }
      if (part) chunks.push(part);
      function next() {
        if (reading!==state) return;
        clearTimeout(state.timer);
        if (!chunks.length) { reading=null; busySpeech(false); return; }
        try {
          const chunk = chunks.shift();
          const u = state.voice = new SpeechSynthesisUtterance(chunk);
          const language = /[\u0900-\u097f]/.test(chunk) ? 'hi' : locale;
          u.lang = language+'-IN'; u.rate = 0.93;
          const voices = synth.getVoices().filter(v=>v.lang?.toLowerCase().split(/[-_]/)[0]===language);
          const preferred = voices.find(v=>v.lang.replace('_','-').toLowerCase()===u.lang.toLowerCase()) || voices[0];
          if (preferred) u.voice = preferred;
          u.onend = () => { if (state.voice===u && !state.remote) next(); };
          u.onerror = fail;
          state.timer = setTimeout(fail, 4500);
          u.onstart = () => {
            if (reading!==state || state.voice!==u || state.remote) return;
            clearTimeout(state.timer);
            state.timer=setTimeout(fail,30000);
          };
          if (synth.paused) synth.resume();
          synth.speak(u);
        } catch { fail(); }
      }
      next();
    };
    if (ref && speechCache?.sid===sid && speechCache.ref===ref && speechCache.parts[0]) return fail();
    if (!clip) return speakLocally();
    try {
      const native=replyId && document.getElementById('m-'+replyId)?.querySelector('audio');
      const player = state.audio = native || new Audio(clip);
      if (native && native.ended) native.currentTime=0;
      if (native) player.onpause=()=>{
        if (reading===state && state.audio===player && !player.ended && player.paused && !player.error) stopSpeech();
      };
      const fallback = () => {
        if (reading!==state || state.audio!==player) return;
        clearTimeout(state.timer);
        player.onplaying=player.onwaiting=player.onerror=player.onpause=player.onended=null;
        state.audio=null; player.pause(); speakLocally();
      };
      player.onplaying = () => { if (reading===state && state.audio===player) clearTimeout(state.timer); else player.pause(); };
      player.onwaiting = () => {
        if (state.audio===player) { clearTimeout(state.timer); state.timer=setTimeout(fallback,16000); }
      };
      player.onended = () => { if (reading===state && state.audio===player) stopSpeech(); };
      player.onerror = fallback;
      state.timer = setTimeout(fallback,16000);
      player.play()?.catch(fallback);
    } catch { speakLocally(); }
  }

  function readLastTurn() {
    if (reading) { stopSpeech(); return; }
    const incoming = [...hist].reverse().filter(m=>m.dir==='in' && (m.text || m.readout));
    const last = incoming[0]?.kind==='any_query' && !incoming[0].turn && incoming[1] ? incoming[1] : incoming[0];
    if (!last) return toast(lang==='hi'?'Abhi koi jawab nahi':'No reply yet');
    const group = last.turn ? hist.filter(m=>m.turn===last.turn && m.dir==='in') : [last];
    const main = primaryReply(group) || last;
    const note = group.find(m=>m.kind==='audio' && (m.audio || m.localVoice));
    readReply(main,note?.audio,note?.id);
  }

  function primaryReply(group) {
    return group.find(m=>m.readout) ||
      group.find(m=>m.text && !['any_query','sample_match','stored','transcript'].includes(m.kind));
  }

  function replyForAudio(note) {
    if (note.turn) return primaryReply(hist.filter(m=>m.turn===note.turn && m.dir==='in' && !m.audio));
    // Legacy chats lack turn IDs. Never cross a user message or another recording.
    for (let i=hist.indexOf(note)-1; i>=0; --i) {
      const prev=hist[i];
      if (prev.dir!=='in' || prev.audio || prev.turn) break;
      if (primaryReply([prev])) return prev;
    }
    return null;
  }

  function readReply(main,clip,replyId=null) {
    if (main.kind==='intro' && lang==='hi') return say('नमस्ते। मैं घर सेतु हूँ। योजना, कागज़ और घर के खर्च में आपकी मदद करूँगा। लिखिए या माइक दबाकर बोलिए।');
    // Older chats saved only the Roman Hindi error, sometimes with a stale audio clip.
    if (main.kind==='voice_failed' && /^Awaaz sunai nahi di/i.test(main.text || '')) {
      return say('मुझे आपकी आवाज़ नहीं सुनाई दी। माइक के पास फिर से बोलिए, या संदेश लिखकर भेजिए।',
        main.data?.voice_reason ? clip : null, 'hi', 'I could not hear you. Please speak closer to the microphone or type your message.',replyId,main.readRef);
    }
    const message = main.readout || main.data?.heard || (lang==='hi' && main.data?.tts_hi) || main.text;
    say(message,clip,main.readLang || lang,'',replyId,main.readRef);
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
    if (b.hasAttribute('data-compare')) return compareCards(b);
    if (b.hasAttribute('data-reply-play')) {
      const id=b.dataset.replyPlay;
      if (reading?.replyId===id) return stopSpeech();
      const note=hist.find(m=>m.id===id && m.dir==='in' && (m.audio || m.localVoice));
      const main=note && replyForAudio(note);
      if (!main) return toast(lang==='hi'?'Asli audio chalaayein':'Use original audio');
      if (reading) stopSpeech();
      return readReply(main,null,id);
    }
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
      sendButton('status', ui('chips')[1]);
    } else if (b.dataset.send === ui('sendCost')) sendButton('cost:start', ui('chips')[3]);
    else if (b.dataset.send) sendText(b.dataset.send);
    else if (b.dataset.docs) $('file').click();
    else if (b.dataset.speak) toggleRead();
  });
  $('btnScript').addEventListener('click', () => {
    const next = lang === 'hi' ? 'en' : 'hi';
    sendButton('lang:' + next, next === 'hi' ? 'हिंदी / Hindi' : 'English');
  });
  document.querySelectorAll('[data-plan]').forEach(b => b.addEventListener('click', () => {
    closeMenu();
    sendButton(b.dataset.plan, b.textContent);
  }));
  $('btnTrace').addEventListener('click', () => {
    closeMenu();
    showTrace = !showTrace; localStorage.setItem(LS.trace, showTrace ? '1' : '0');
    toast(showTrace ? ui('traceOn') : ui('traceOff')); redraw();
  });
  function newCase() { stopSpeech(); speechCache=null; localStorage.removeItem('gs_story'); localStorage.removeItem('gs_seen_' + sid);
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
    const latest = [...hist].reverse().find(m => ['funding_options','loan_terms','funding_chosen','loan_pending','receipt','need_cost','cost','plan_changed','scheme_chosen'].includes(m.kind));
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
  window.GSChat = { stopSpeech, poll, newCase, sendImageUrl, sendText, toast, scroll };

  setStatus(); redraw(); setAction(); flush();
  // offline shell: next time the chat opens even without network (messages wait in the queue)
  if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
