"""Browser layout smoke test with synthetic responses. Run from repository root."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1] / 'app/static'
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
    page = browser.new_page()
    page.set_default_timeout(4000)
    subject = dict(readinessPercent=80, caseVersion=123, largestStageGapInr=1234567, openBlockers=2,
                   checks=[dict(check=t, done=i != 4) for i,t in enumerate([
                       'Zameen ki jaankari','Documents (Aadhaar + zameen ke kagaz)','Naam milaan',
                       'Yojana jaanch','Kharcha aur paise ka plan (bina kami)'])],
                   schemes=[dict(scheme=k,status='POTENTIAL_MATCH') for k in ['PMAY-G','AAY']],
                   note='Readiness checklist — not eligibility, sanction or loan approval. Gram Sabha / official verification is final.')
    def handle(route):
        url = route.request.url
        if '/static/' in url:
            return route.fulfill(path=root/url.split('/')[-1].split('?')[0])
        if url.endswith('/issuer'):
            return route.fulfill(json={'did':'did:key:z'+'x'*47})
        if url.endswith('/verify') and route.request.method == 'POST':
            mode = route.request.post_data_json['jws'].split('.')[0]
            return route.fulfill(json=dict(valid=mode!='bad',current=mode=='good',reason_hi='Signature does not match.',
                credential=dict(credentialSubject=subject, validFrom='2026-11-12',validUntil='2027-01-12')))
        if url=='https://demo.test/verify':
            return route.fulfill(path=root/'verify.html')
        route.abort()
    page.route('**/*', handle)
    failures=[]
    for width,height in [(320,568),(360,640),(375,667),(390,844),(768,1024),(1024,600),(1366,768),(1440,900)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.goto('https://demo.test/verify')
        for mode in ['empty','good','old','bad']:
            if mode!='empty':
                page.fill('#code', mode+'.a.b')
                page.click('#go')
                page.wait_for_selector({'good':'.v-ok','old':'.v-warn','bad':'.v-bad'}[mode])
            diff=page.evaluate('[document.documentElement.scrollWidth-innerWidth,document.documentElement.scrollHeight-innerHeight]')
            if any(diff):
                failures.append((width,height,mode,diff))
            if mode=='old' and os.getenv('VERIFY_SHOTS'):
                page.screenshot(path=f'/tmp/verify{width}.png',full_page=True)
    browser.close()
    assert not failures, failures
    print('32 verify layouts passed')
