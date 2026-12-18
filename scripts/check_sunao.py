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
    assert button.get_attribute("aria-pressed") == "false"
    assert "Gnani" not in page.locator("body").inner_text()
    old = page.locator('[data-reply-play="oldAudio"]')
    white = page.locator('[data-reply-play="c"]')
    assert page.locator('[data-reply-play]').count() == 2
    assert page.locator('audio[src="/mine.wav"]').is_visible()
    page.evaluate("window.played=null")
    page.set_viewport_size({"width":360,"height":760})
    old.click()
    assert page.evaluate('calls.at(-1)') == ["en-IN","Older response"]
    white.click()
    assert page.evaluate('calls.at(-1)') == ["hi-IN","घर की लागत 100 रुपये"]
    assert old.get_attribute('aria-pressed')=='false'
    assert white.get_attribute('aria-pressed')=='true'
    assert page.evaluate('played') is None
    white.click()
    assert button.get_attribute('aria-pressed')=='false'
    white.click()
    page.evaluate("lastU.onend()")
    assert white.get_attribute('aria-pressed')=='false'
    white.click()
    button.click()
    assert white.get_attribute('aria-pressed')=='false'
    page.locator('.reply-original summary').last.click()
    assert page.locator('audio[src="/test.wav"]').is_visible()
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
    assert page.locator('[data-reply-play]').last.get_attribute("aria-pressed")=="true"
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
    assert page.evaluate("calls.at(-1)[0]")=="hi-IN"
    assert "आवाज़ नहीं सुनाई दी" in page.evaluate("calls.at(-1)[1]")
    button.click()
    page.evaluate("speechSynthesis.getVoices=()=>[{lang:'en-IN'}]")
    button.click()
    assert page.evaluate("calls.at(-1)[0]")=="en-IN"
    assert "I could not hear" in page.evaluate("calls.at(-1)[1]")
    # Local speech when the server has no clip. A blocked autoplay must leave replay available.
    page.route("**/api/channel/inbound", lambda route: route.fulfill(json={"replies":[
        dict(kind="question", text="Savings?", readout="Your savings?", readout_lang="en")]}))
    page.evaluate("() => {window.speechSynthesis.speak=u=>u.onerror()}")
    page.fill("#text","confirmed voice")
    page.evaluate("document.querySelector('#text').dataset.voiceDraft='1'")
    page.press("#text","Enter")
    page.wait_for_function("document.querySelectorAll('[data-reply-play]').length===4")
    page.evaluate("() => {window.speechSynthesis.speak=u=>window.replayed=u.text}")
    page.locator('[data-reply-play]').last.click()
    assert page.evaluate("window.replayed")=="Your savings?"
    browser.close()
    print("PASS layout, primary answer, fallback, Hindi voice, stop and audio completion")
