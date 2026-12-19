"""Playwright smoke test against a local demo. Speech and recorded audio are simulated."""
import os
import sys
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page(service_workers="block")
    page.set_default_timeout(3500)
    page.add_init_script("""
    localStorage.setItem('gs_lang','hi');
    localStorage.setItem('gs_hist',JSON.stringify([
      {id:'old',dir:'in',text:'Older response',readLang:'en'},
      {id:'oldAudio',dir:'in',kind:'audio',audio:'/old.wav'},
      {id:'mine',dir:'out',audio:'/mine.wav'},
      {id:'a',dir:'in',kind:'cost',turn:'x',readout:'घर की लागत 100 रुपये',readLang:'hi',text:'visible'},
      {id:'b',dir:'in',turn:'x',kind:'any_query',text:'anything else?'},
      {id:'c',dir:'in',turn:'x',kind:'audio',audio:'/test.wav'}
    ]));
    window.calls=[];window.cancels=0;
    Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
      getVoices:()=>[{lang:'en-US'},{lang:'hi-IN'},{lang:'en-IN'}],
      speak:u=>{window.lastU=u;calls.push([u.voice.lang,u.text])},cancel:()=>window.cancels++}});
    window.SpeechSynthesisUtterance=class{constructor(s){this.text=s}};
    HTMLMediaElement.prototype.play=function(){
      window.played=this.getAttribute("src");window.clip=this;
      if (!window.success) return Promise.reject(Error("expired"));
      this.onplaying?.();return Promise.resolve();
    };
    window.Audio=class{
      constructor(url){this.url=url}
      play(){window.played=this.url;window.clip=this;
        if (!window.success) return Promise.reject(Error('expired'));
        this.onplaying();return Promise.resolve()}
      pause(){this.paused=true}
      removeAttribute(){}
    };
    """)
    page.goto(sys.argv[1].rstrip("/")+"/chat")
    button = page.locator("#chips button").first
    for width in [320,360,1366]:
        page.set_viewport_size({"width":width,"height":780})
        assert page.locator("#chips button span").all_text_contents()[:2] == ["Sunao","Mera status"]
        assert page.locator("#chips").evaluate("el=>el.scrollWidth<=el.clientWidth && [...el.children].every(b=>b.scrollWidth<=b.clientWidth)")
    assert button.get_attribute("aria-pressed")=="true"
    button.click()
    assert button.get_attribute("aria-pressed")=="false"
    assert page.evaluate("window.played===undefined")
    button.click()
    assert page.evaluate("played") == "/test.wav"
    assert page.evaluate("calls") == [["hi-IN","घर की लागत 100 रुपये"]]
    assert button.inner_text().strip() == "Roko"
    button.click()
    page.evaluate("lastU.onend()")
    assert page.evaluate("cancels") == 1
    assert button.inner_text().strip() == "Sunao"
    page.evaluate("window.success=true")
    button.click()
    assert page.evaluate("calls.length") == 1
    page.evaluate("clip.onended()")
    assert button.get_attribute("aria-pressed") == "true"
    button.click()
    assert "Gnani" not in page.locator("body").inner_text()
    assert page.locator('#log audio[controls]').count()==3
    assert not page.locator('.reply-original,[data-reply-play]').count()
    assert page.locator('audio[src="/mine.wav"]').is_visible()
    assert page.locator('audio[src="/test.wav"]').is_visible()
    page.set_viewport_size({"width":360,"height":760})
    heard = "मेरा घर गाँव में है।"
    page.route("**/api/channel/inbound", lambda route: route.fulfill(json={"replies":[
        dict(kind="voice_preview", text="Check the words below.", data={"heard":heard},
             readout=heard, readout_lang="hi")]}))
    page.evaluate("""localStorage.setItem('gs_queue',JSON.stringify([
      {qid:'note',msg_id:'m1',kind:'audio',file:'data:audio/wav;base64,AAAA'}]))""")
    page.reload()
    page.locator("[data-retry-voice]").wait_for()
    assert page.locator("#text").input_value() == heard
    assert page.locator("#log").inner_text().count(heard) == 1
    assert "Gnani" not in page.locator("body").inner_text()
    button.click()
    assert page.evaluate("calls") == [["hi-IN",heard]]
    assert page.evaluate("window.played === undefined")
    def reply_audio(route):
        assert route.request.post_data_json["reviewed_voice"]
        route.fulfill(json={"replies":[dict(kind="question",text="Savings?",readout="आपकी बचत कितनी है?",readout_lang="hi"),
                                      dict(type="audio",kind="voice_reply",url="/answer.wav")]})
    page.route("**/api/channel/inbound", reply_audio)
    page.evaluate("window.success=true")
    page.press("#text","Enter")
    page.wait_for_function("window.played==='/answer.wav'")
    assert page.locator('audio[src="/answer.wav"]').is_visible() and button.inner_text().strip()=="Roko"
    page.evaluate("clip.onended()")
    assert button.inner_text().strip()=="Sunao"
    page.evaluate("window.played=null")
    page.route("**/api/channel/inbound", lambda route: route.fulfill(json={"replies":[
        dict(kind="voice_failed", text="Awaaz sunai nahi di. Phone munh ke paas rakh kar dobara bolein, ya likh kar bhejein.")]}))
    page.evaluate("GSChat.sendText('test')")
    page.get_by_text("Awaaz sunai nahi di.", exact=False).wait_for()
    assert button.inner_text().strip()=="Sunao"
    assert page.evaluate("played===null")
    button.click()
    button.click()
    assert page.evaluate("calls.at(-1)[0]")=="hi-IN"
    assert "आवाज़ नहीं सुनाई दी" in page.evaluate("calls.at(-1)[1]")
    button.click()
    page.evaluate("speechSynthesis.getVoices=()=>[{lang:'en-IN'}]")
    button.click()
    assert page.evaluate("calls.at(-1)[0]")=="en-IN"
    assert "I could not hear" in page.evaluate("calls.at(-1)[1]")
    # When muted a typed turn has no clip and must not autoplay or reuse a previous answer.
    button.click()
    requests=[]
    def speak(route):
        requests.append(route.request.post_data_json)
        route.fulfill(body=b"voice",content_type="audio/wav",headers={"X-Speech-Parts":"1"})
    page.route("**/api/channel/readout", speak)
    page.route("**/api/channel/inbound", lambda route:route.fulfill(json={"replies":[
        dict(kind="scheme_info", text="Scheme details", readout="योजना की जानकारी", readout_lang="hi"),
        dict(kind="any_query", text="Anything else?")]}))
    page.evaluate("GSChat.sendText('scheme question')")
    page.get_by_text("Anything else?",exact=False).last.wait_for()
    page.wait_for_function("document.querySelector('#log').innerText.includes('Scheme details')")
    assert not requests and button.inner_text().strip()=="Sunao"
    button.click()
    page.wait_for_function("window.played?.startsWith('blob:')")
    assert len(requests)==1 and requests[0]["msg_id"]==page.evaluate("JSON.parse(localStorage.gs_hist).at(-2).readRef")
    page.evaluate("clip.onended()")
    button.click()
    button.click()
    assert len(requests)==1
    page.evaluate("clip.onended()")
    # A browser may accept speak() but never start speaking.
    page.evaluate("() => { window.played=null; speechSynthesis.getVoices=()=>[{lang:'hi-IN'}]; speechSynthesis.speak=()=>{} }")
    page.evaluate("GSChat.sendText('next question')")
    page.wait_for_function("JSON.parse(localStorage.gs_hist).filter(m=>m.text==='Scheme details').length===2")
    page.wait_for_function("window.played?.startsWith('blob:')", timeout=8000)
    assert len(requests)==2 and requests[1]["msg_id"]!=requests[0]["msg_id"]
    page.evaluate("clip.onended()")
    page.evaluate("speechSynthesis.getVoices=()=>[{lang:'en-IN'}]")
    page.unroute("**/api/channel/readout")
    page.route("**/api/channel/readout",lambda route:route.fulfill(status=503))
    # Local speech when the server has no clip. A blocked autoplay must leave replay available.
    page.route("**/api/channel/inbound", lambda route: route.fulfill(json={"replies":[
        dict(kind="question", text="Savings?", readout="Your savings?", readout_lang="en")]}))
    page.evaluate("() => {window.speechSynthesis.speak=u=>u.onerror()}")
    page.fill("#text","confirmed voice")
    page.evaluate("document.querySelector('#text').dataset.voiceDraft='1'")
    page.press("#text","Enter")
    page.wait_for_function("document.querySelectorAll('[data-reply-play]').length===1")
    page.wait_for_function("document.querySelector('[data-speak]').innerText.trim()==='Sunao'")
    page.evaluate("() => {window.speechSynthesis.speak=u=>window.replayed=u.text}")
    page.locator('[data-reply-play]').last.click()
    assert page.evaluate("window.replayed")=="Your savings?"
    assert button.get_attribute("aria-pressed")=="true"
    button.click()
    page.reload()
    assert button.get_attribute("aria-pressed")=="false"
    assert page.evaluate("calls.length===0")
    assert button.evaluate("el=>getComputedStyle(el).backgroundColor")=="rgb(229, 247, 241)"
    button.click()
    assert button.evaluate("el=>getComputedStyle(el).backgroundColor")=="rgb(7, 94, 84)"
    page.evaluate("window.calls=[]")
    page.fill("#text","typed only")
    page.press("#text","Enter")
    page.wait_for_function("window.calls.some(c=>c[1]==='Your savings?')")
    assert button.inner_text().strip()=="Roko"
    button.click()
    assert button.get_attribute("aria-pressed")=="false"
    browser.close()
    print("PASS layout, primary answer, fallback, Hindi voice, stop and audio completion")
