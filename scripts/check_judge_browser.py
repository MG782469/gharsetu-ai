"""Optional Playwright walkthrough using fictional data and simulated actions.

Start a DEMO_PUBLIC server, then run this script with its URL. It creates a new
case and submits a simulated application. No account details or saved cookies.
"""
import argparse
import os
import time

from playwright.sync_api import sync_playwright


def check_retry(page):
    """Induce exactly one local 429. Check that reloading preserves the queue."""
    attempts = []

    def intercept(route):
        attempts.append((time.monotonic(), route.request.post_data_json["msg_id"]))
        if len(attempts) == 1:
            route.fulfill(status=429, headers={"Retry-After": "2"}, json={"replies": []})
        else:
            route.continue_()

    path = "**/api/channel/inbound"
    page.route(path, intercept)
    page.click('[data-bid="__start"]')
    page.wait_for_function("JSON.parse(localStorage.gs_queue || '[]')[0]?.retryAt > Date.now()")
    page.reload()
    page.wait_for_selector('[data-bid="consent:yes"]:enabled')
    page.unroute(path, intercept)
    assert len(attempts) == 2 and attempts[1][1] == attempts[0][1]
    assert attempts[1][0] - attempts[0][0] >= 2
    assert page.evaluate("JSON.parse(localStorage.gs_queue).length") == 0
    print("PASS  queued retry after reload, original message ID")


def walkthrough(page, base, retry=False):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base.rstrip("/") + "/chat", wait_until="domcontentloaded")
    count = 0

    def step(value):
        nonlocal count
        with page.expect_response("**/api/channel/inbound") as received:
            if value.startswith("@fund:"):
                page.locator(f'[data-bid^="{value[1:]}:v"]:enabled').last.click()
            elif value.startswith("@"):
                page.locator(f'[data-bid="{value[1:]}"]:enabled').last.click()
            elif value.endswith(".png"):
                page.locator(f'[data-sample="/samples/{value}"]').click()
            elif value == "status":
                page.click('[data-send="my status"]')
            else:
                page.fill("#text", value)
                page.press("#text", "Enter")
        assert received.value.ok, (count, received.value.status)
        count += 1
        data = received.value.json()
        print(count, [item["kind"] for item in data["replies"]], flush=True)
        return data

    def phone(role):
        page.click("#switchBtn")
        page.click(f'#phoneMenu [data-role="{role}"]')

    def bank(action):
        with page.expect_response("**/act") as response:
            page.click(f'[data-case="{cid}"][data-act="{action}"]')
        assert response.value.json()["ok"]

    def agree(action):
        button = page.locator(f'[data-bid^="approve:{action}:"]:enabled').last
        button.wait_for()
        assert step("@" + button.get_attribute("data-bid"))["replies"][0]["kind"] == "receipt"

    assert page.locator('.side-actions a[href="/"]').inner_text().strip()=="Dashboard"
    assert "JanAI Cafe Dashboard" in page.locator('.side-actions a[href="/dashboard"]').inner_text()
    if retry:
        check_retry(page)
    else:
        step("@__start")
    for item in (
        "@consent:yes",
        "I am Ramesh Lal from Bero village, Ranchi district, Jharkhand. "
        "Our family earns Rs 9000 per month and has Rs 50000 in savings.",
        "@confirm:yes", "40000", "@confirm:yes", "@scheme:PMAY-G", "aadhaar_sample.png",
        "land_record_mismatch.png", "pan_sample.png", "land_record_corrected.png",
        "What should I do if my name is not included in the PMAY-G beneficiary list?",
        "What should I do in order to increase the housing readiness?",
        "@cost:start", "Sundarpur, Ranchi", "834006", "@cost:village", "@cost:250", "1", "expenses 6000",
        "@confirm:yes", "@fund:own_labour", "@fund:terms", "@fund:shg_loan_12",
    ):
        if item == "@scheme:PMAY-G":
            deck=page.locator(".scheme-list").last
            deck.wait_for()
            assert deck.locator("article").count()==4
            assert deck.locator('[data-bid="scheme:SELF"]').is_enabled()
            assert deck.locator('[data-bid="scheme:BLC"]').is_disabled()
            assert not deck.locator('[data-bid="qa:options"]').count()
            compare=deck.locator('[data-compare]').first
            compare.click()
            deck.locator("select").select_option(label="Abua Awas Yojana")
            assert "Abua Awas Yojana" in deck.locator("table").inner_text()
            assert deck.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            compare.click()
        data = step(item)
        if item=="1":
            detail=data["replies"][0]["data"]
            assert (detail["rate_inr"],detail["total_inr"])==(1190,297500)
        if "housing readiness" in item:
            assert data["replies"][0]["kind"]=="case_answer"
            assert "Housing readiness" in data["replies"][0]["text"]
        if item=="@fund:own_labour":
            assert "Estimated labour saving" in data["replies"][0]["text"]
            page.locator("#log strong").filter(has_text="Estimated labour saving").last.wait_for()
        if "beneficiary list" in item:
            assert data["replies"][0]["kind"] == "scheme_info"
            assert "Panchayat" in data["replies"][0]["text"]
        if item == "land_record_mismatch.png":
            assert any(r["kind"] == "blocker" for r in data["replies"])
    cid = data["case_id"]
    page.wait_for_selector('[data-bid^="fund:"]:enabled', state="detached")
    page.reload()
    page.wait_for_selector("#action")
    assert not page.locator('[data-bid^="fund:"]:enabled').count()
    assert step("status")["replies"][0]["data"]["passport"]["readiness_pct"] == 80
    # One extra family turn to exercise the previous 41st-request failure.
    assert step("status")["replies"][0]["data"]["passport"]["readiness_pct"] == 80
    page.locator("[data-family-qr]").last.click()
    page.locator('a[download^="GharSetu"]').last.wait_for()
    assert page.locator('img[alt$="Passport QR"]').last.evaluate("img => img.decode().then(() => img.naturalWidth > 0)")
    phone("bank")
    page.click("#otpGo")
    bank("request_pack")
    phone("family")
    agree("share_readiness_pack")
    phone("bank")
    page.get_by_text("Pending decision", exact=True).first.wait_for()
    bank("passport")
    page.locator("#roleExtra .qrcard a").last.wait_for()
    signed_url = page.locator("#roleExtra .qrcard a").last.get_attribute("href")
    verify = page.context.browser.new_page()
    verify.set_viewport_size(page.viewport_size)
    verify.goto(signed_url, wait_until="domcontentloaded")
    verify.locator(".v-ok").wait_for(timeout=8000)
    assert verify.locator(".checks li").count() == 5
    assert verify.evaluate("document.documentElement.scrollHeight <= innerHeight && document.documentElement.scrollWidth <= innerWidth")
    print("PASS  signed QR opens in one viewport", flush=True)
    verify.close()
    bank("sanction_loan")
    phone("family")
    assert step("status")["replies"][0]["data"]["passport"]["readiness_pct"] == 100
    agree("request_eligibility_review")
    data = step("@status:checks")
    for _ in range(18):
        question = data["replies"][-1]
        if question["kind"] != "question":
            break
        field = question["data"]["field"]
        if question.get("buttons"):
            data = step(f"@fact:{field}:no")
        else:
            data = step({"house_condition": "kutcha", "rooms": "1"}.get(field, "0"))
            if data["replies"][-1]["kind"] == "readback":
                data = step("@confirm:yes")
    agree("submit_scheme_application")
    page.get_by_text("Scheme application submitted.", exact=False).last.wait_for()
    assert not errors, errors
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("PASS  simulated family and bank workflow")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--test-retry", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        width, height = (1366, 860) if args.desktop else (360, 800)
        page = browser.new_page(viewport={"width": width, "height": height},
                                service_workers="block" if args.test_retry else "allow")
        page.set_default_timeout(65000)
        walkthrough(page, args.base, args.test_retry)
        browser.close()
