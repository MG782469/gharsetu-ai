(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const phrases = {
    en: ['Please show my application status'],
    hi: ['मेरे आवेदन की स्थिति बताइए', 'mere aavedan ki sthiti bataiye', 'mere avedan ki sthiti bataiye'],
    mix: ['Meri family ki income kitni hai', 'मेरी family की income कितनी है', 'मेरी फैमिली की इनकम कितनी है']
  };
  const locations = {
    en:['My village is Rampur and my plot number is 24','My village is Rampur and my plot number is twenty four'],
    hi:['मेरा गाँव रामपुर है और खसरा नंबर 24 है','मेरा गांव रामपुर है और खसरा नंबर 24 है','मेरा गाँव रामपुर है और खसरा नंबर चौबीस है','मेरा गांव रामपुर है और खसरा नंबर चौबीस है'],
    mix:['Mera village Rampur hai aur plot number 24 hai','मेरा विलेज रामपुर है और प्लॉट नंबर 24 है','मेरा विलेज रामपुर है और प्लॉट नंबर चौबीस है','मेरा village रामपुर है और plot number 24 है']
  };
  const reference=lang=>(el('topic').value==='location'?locations:phrases)[lang];
  const scores=new Map();
  const normalize = s => s.normalize('NFC').replace(/[०-९]/g,c=>String(c.charCodeAt(0)-2406)).toLowerCase().replace(/[\p{P}\s]+/gu,' ').trim();
  let clip, url, recorder, busy=false, recording=false, take=0, controller, generation=0;
  const note = msg => { el('feedback').textContent = msg; };
  function sync() {
    for (const key of ['language','topic','speaker','room','engine','filter','allow','save','clear']) el(key).disabled=busy||recording;
    el('check').disabled=busy||recording||!clip||!el('allow').checked;
    el('record').disabled=busy||!!(recording&&!recorder);
    el('recordLabel').textContent=recording?'Stop':'Record';
    el('record').classList.toggle('on', recording);
  }
  function discard() {
    if (url) URL.revokeObjectURL(url);
    url=null; clip=null; el('play').pause(); el('play').removeAttribute('src'); el('play').hidden=true;
    el('allow').checked=false; el('level').value=0; el('duration').textContent='Up to 15 seconds';
  }
  function language() {
    const lang=el('language').value;
    el('phrase').textContent=reference(lang)[0];
    el('phrase').lang=lang==='hi'?'hi':'en';
    el('engine').value=lang==='hi'?'hindi':'codemix';
    discard(); note(''); sync();
    el('signal').textContent='Your recording stays on this device until you choose Check transcript.';
  }
  el('topic').onchange=el('language').onchange=language;
  el('room').onchange=el('speaker').onchange=()=>{
    discard();note('Record a fresh clip for this speaker and background.');
    el('signal').textContent='Ready for a new recording.';sync();
  };
  el('allow').onchange=sync;
  el('engine').onchange=()=>{el('allow').checked=false;note('');sync();};
  el('record').onclick=async()=>{
    if (recorder) {recorder.stop(); return;}
    const ticket=++generation;
    discard(); note(''); recording=true; sync();
    el('signal').textContent='Allow microphone access when prompted.';
    try {
      const r=await VaaniVoice.start({maxSeconds:15,onTick:s=>el('duration').textContent=s+' / 15 s',onLevel:l=>el('level').value=l});
      if (ticket!==generation) {r.result.catch(()=>{});r.cancel();return;}
      recorder=r; sync(); el('signal').textContent='Recording… speak now, then tap Stop.';
      const result=await r.result;
      if (ticket!==generation) return;
      clip=result.wav; take++;
      url=URL.createObjectURL(clip);el('play').src=url;el('play').hidden=false;
      el('duration').textContent='Clip '+take+' · '+result.seconds.toFixed(1)+' s';
      el('signal').textContent=result.warning || 'Ready. Play it back before checking.';
    } catch(e) {
      if (ticket===generation) el('signal').textContent=e.message.includes('permission')?'Microphone unavailable. Check browser permission or another recording app.':'No usable recording. Try again and speak for at least one second.';
    } finally {
      if (ticket===generation) {el('level').value=0;recording=false;recorder=null;sync();}
    }
  };
  el('check').onclick=async()=>{
    if (el('check').disabled) return;
    busy=true;sync();note('Checking transcript…');
    const data=new FormData(), engine=el('engine'), lang=el('language').value;
    data.append('file',clip,'check.wav');data.append('voice_profile',engine.value);
    data.append('denoise',el('filter').checked?'1':'0');data.append('consent','1');
    const start=performance.now();
    controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),75000);
    try {
      const res=await fetch('/api/voice/check',{method:'POST',body:data,signal:controller.signal});
      const item=await res.json();
      if (!res.ok) {note(item.detail || 'Try again in a minute.');return;}
      const matches=value=>!!value && reference(lang).some(s=>normalize(s)===normalize(value));
      const match=matches(item.heard);
      const altMatch=item.hindi_alternative ? matches(item.hindi_alternative) : null;
      const row=document.createElement('li'), meta=document.createElement('small'), heard=document.createElement('strong'), outcome=document.createElement('span');
      const group=[el('speaker').value,el('language').selectedOptions[0].textContent,el('topic').selectedOptions[0].textContent,
        el('room').value,engine.selectedOptions[0].textContent,el('filter').checked?'filtered':'original'].join(' · ');
      if (!scores.has(group)) scores.set(group,new Map());
      scores.get(group).set(take,{match,altMatch});
      el('score').replaceChildren();
      for (const [key,samples] of scores) {
        const line=document.createElement('small');
        const values=[...samples.values()];
        const alts=values.filter(x=>x.altMatch!==null);
        line.textContent=key+' — Primary '+values.filter(x=>x.match).length+'/'+values.length+
          (alts.length?' · Alternative '+alts.filter(x=>x.altMatch).length+'/'+alts.length:'');
        el('score').append(line,document.createElement('br'));
      }
      meta.textContent=el('speaker').value+' · '+el('room').value+' · Clip '+take+' · '+engine.selectedOptions[0].text+' · Filter '+(el('filter').checked?'on':'off')+' · '+((performance.now()-start)/1000).toFixed(1)+' s';
      heard.textContent=item.heard; outcome.textContent=match?'Phrase matched':'Compare with “'+reference(lang)[0]+'”';
      outcome.className=match?'pass':'warn';row.append(meta,heard,outcome);
      if (item.hindi_alternative) {
        const alt=document.createElement('p');
        alt.textContent=(altMatch?'Hindi alternative matched':'Hindi comparison')+' · '+item.hindi_alternative;
        if(item.location_hint) outcome.textContent+=(item.location_hint==='heard' ?
          ' · More place details in Hinglish. Verify spelling.' : ' · More place details in Hindi. Verify spelling.');
        row.append(alt);
        const names=[item.villages?.heard,item.villages?.hindi_alternative].filter(Boolean);
        if (names.length) {
          const places=document.createElement('strong');
          places.textContent='Check village spelling · '+[...new Set(names)].join(' / ');
          row.append(places);
        }
      }
      el('results').prepend(row);el('history').hidden=false;note(match?'Phrase matched.':'Compare the transcript with the practice phrase below.');
      el('history').scrollIntoView({block:'nearest'});
    } catch {note('The test did not finish. Check your connection before retrying.');}
    finally {clearTimeout(timeout);busy=false;sync();}
  };
  el('save').onclick=()=>{
    localStorage.setItem('gs_voice_profile',el('engine').value);
    localStorage.setItem('gs_noise',el('filter').checked?'1':'0');
    note('Saved on this device. Chat will use '+el('engine').selectedOptions[0].text+'.');
  };
  el('clear').onclick=()=>{scores.clear();el('score').replaceChildren();el('results').replaceChildren();el('history').hidden=true;language();};
  window.addEventListener('pagehide',()=>{
    generation++;controller?.abort();recorder?.cancel();recorder=null;recording=false;
    scores.clear();el('score').replaceChildren();el('results').replaceChildren();el('history').hidden=true;language();
  });
  language();
})();
