"""Capture genuine Project 23 Chromium Web workflow and state evidence."""
import argparse
import base64
import hashlib
import json
import platform
from pathlib import Path
import subprocess
import tempfile

from playwright.sync_api import expect, sync_playwright

from verify import SAMPLES, emit_checks, running


def screenshot(page, root, week, filename):
    page.screenshot(path=root / f"Week_{week}" / f"W{week}_P23_{filename}.png", full_page=True, animations="disabled")


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def refresh(page):
    # The iconic refresh control can temporarily lose its accessibility node
    # during loading. Drive the visual control at the fixed desktop viewport.
    page.mouse.click(page.viewport_size["width"] - 74, 139)
    page.mouse.move(264, 58)
    page.wait_for_timeout(220)


def text(page, value):
    return page.get_by_text(value, exact=True).first


def enable_semantics(page):
    placeholder = page.locator("flt-semantics-placeholder")
    placeholder.wait_for(state="attached")
    placeholder.evaluate("(element) => element.click()")
    page.get_by_role("button", name="Sign in", exact=True).wait_for()


def sign_in(page, demo, username):
    enter(page, page.get_by_role("textbox", name="Username", exact=True), username)
    enter(page, page.get_by_label("Password", exact=True), demo.passwords[username])
    button(page, "Sign in").click()
    expect(button(page, "Sign out")).to_be_visible()


def sign_out(page):
    button(page, "Sign out").click()
    expect(button(page, "Sign in")).to_be_visible()


def enter(page, locator, value):
    locator.click()
    page.keyboard.press("End")
    page.keyboard.press("Shift+Home")
    page.keyboard.press("Backspace")
    page.keyboard.insert_text(value)


def reference(page, name, value):
    enter(page, page.get_by_role("textbox", name=f"{name} reference", exact=True), value)


def browser_workflow(browser, demo, output):
    page = browser.new_page(viewport={"width": 1380, "height": 1050}, device_scale_factor=1)
    issues = []
    page.on("pageerror", lambda error: issues.append(str(error)))
    page.goto(demo.base, wait_until="networkidle")
    enable_semantics(page)
    screenshot(page, output, 18, "01_Sign_In")
    sign_in(page, demo, "student")
    expect(text(page, "Draft")).to_be_visible()
    screenshot(page, output, 13, "01_Student_Checklist")
    reference(page, "Enrollment application", "x!")
    button(page, "Submit checklist").click()
    expect(text(page, "Use 3–32 letters, numbers, or hyphens.")).to_be_visible()
    screenshot(page, output, 15, "01_Invalid_Reference")
    reference(page, "Enrollment application", SAMPLES["application"])
    button(page, "Submit checklist").click()
    expect(text(page, "Needs correction")).to_be_visible()
    screenshot(page, output, 13, "02_Deficiency_Notice")
    screenshot(page, output, 18, "02_Missing_Items")

    demo.change_database("UPDATE jobs SET due=? WHERE kind='Deadline escalation'", (0,))
    button(page, "Activity").click()
    page.set_default_timeout(6000)
    messages = (
        "Reminder: complete the missing checklist items.",
        "Enrollment deadline passed. Follow-up is requested.",
    )
    for _ in range(15):
        refresh(page)
        snapshot = page.locator("body").aria_snapshot()
        if all(message in snapshot for message in messages):
            break
        page.wait_for_timeout(500)
    else:
        raise AssertionError(f"Notification messages did not appear: {snapshot}")
    screenshot(page, output, 13, "03_Reminder_And_Escalation")

    button(page, "My checklist").click()
    reference(page, "Previous academic record", SAMPLES["record"])
    reference(page, "Enrollment clearance", SAMPLES["clearance"])
    button(page, "Save corrections").click()
    expect(text(page, "Ready for review")).to_be_visible()
    screenshot(page, output, 17, "01_Student_Correction")
    screenshot(page, output, 18, "03_Ready_For_Review")
    sign_out(page)

    sign_in(page, demo, "reviewer")
    expect(button(page, "Verify checklist")).to_be_visible()
    screenshot(page, output, 17, "02_Reviewer_Queue")
    button(page, "Verify checklist").click()
    expect(text(page, "Verification complete. Your enrollment checklist has been approved.")).to_be_visible()
    screenshot(page, output, 18, "04_Reviewer_Verified")
    screenshot(page, output, 15, "02_Verified_Checklist")
    sign_out(page)
    sign_in(page, demo, "student")
    expect(text(page, "Complete")).to_be_visible()
    screenshot(page, output, 18, "05_Student_Completion")

    page.route("**/api/cases", lambda route: route.abort("failed"))
    refresh(page)
    expect(text(page, "The service could not be reached. Check the connection and try again.")).to_be_visible()
    screenshot(page, output, 16, "01_Network_Error")
    page.unroute("**/api/cases")
    refresh(page)
    expect(text(page, "The service could not be reached. Check the connection and try again.")).to_have_count(0)
    expect(text(page, "Complete")).to_be_visible()
    screenshot(page, output, 16, "02_Refresh_Recovery")
    waiting = []
    hold = lambda route: waiting.append(route)
    page.route("**/api/cases", hold)
    refresh(page)
    assert len(waiting) == 1, "The browser did not dispatch the delayed request."
    screenshot(page, output, 16, "04_Loading_State")
    waiting[0].continue_()
    page.unroute("**/api/cases", hold)
    page.wait_for_timeout(350)

    page.set_viewport_size({"width": 390, "height": 844})
    expect(text(page, "Complete")).to_be_visible()
    page.wait_for_timeout(500)
    screenshot(page, output, 17, "03_Mobile_Completion")
    screenshot(page, output, 16, "03_Responsive_Layout")
    if issues:
        raise AssertionError(f"Browser uncaught errors: {issues}")
    page.close()


def secure_workflow(browser_type, binary, cert, demo, output):
    command = ["openssl", "x509", "-in", str(cert), "-pubkey", "-noout"]
    public = subprocess.run(command, check=True, capture_output=True).stdout
    der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"],
                         input=public, check=True, capture_output=True).stdout
    pin = base64.b64encode(hashlib.sha256(der).digest()).decode()
    browser = browser_type.launch(executable_path=binary, args=["--no-sandbox", f"--ignore-certificate-errors-spki-list={pin}"])
    page = browser.new_page(viewport={"width": 1380, "height": 960})
    response = page.goto(demo.base, wait_until="networkidle")
    tls = response.security_details()
    assert tls and tls.get("protocol", "").startswith("TLS")
    enable_semantics(page)
    screenshot(page, output, 14, "01_HTTPS_Sign_In")
    sign_in(page, demo, "student")
    expect(text(page, "Draft")).to_be_visible()
    screenshot(page, output, 14, "02_Protected_Student_Portal")
    (output / "Week_14" / "W14_P23_Chromium_Transport.json").write_text(json.dumps({
        "loopback_url": demo.base,
        "protocol": tls["protocol"],
        "certificate_issuer": tls["issuer"],
        "certificate_subject": tls["subjectName"],
        "trust_scope": "Temporary local test certificate fingerprint explicitly trusted for this run.",
    }, indent=2))
    browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium", required=True)
    args = parser.parse_args()
    for week in range(13, 19):
        (args.output / f"Week_{week}").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary, sync_playwright() as playwright:
        tmp = Path(temporary)
        cert, key = tmp / "cert.pem", tmp / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-keyout", str(key), "-out", str(cert), "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                       check=True, capture_output=True)
        with running(tmp / "browser.sqlite", ["--reminder-seconds", "2"]) as demo:
            browser = playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
            browser_workflow(browser, demo, args.output)
            version = browser.version
            browser.close()
        with running(tmp / "browser-tls.sqlite", tls=(cert, key)) as demo:
            secure_workflow(playwright.chromium, args.chromium, cert, demo, args.output)

    emit_checks(args.output / "Week_15" / "W15_P23_Browser_Test_Results.csv", [
        ("UI01", "Invalid reference format", "Client validation shown", "Client validation shown", "PASS"),
        ("UI02", "Incomplete submission", "Deficiency displayed", "Deficiency displayed", "PASS"),
        ("UI03", "Reviewer and student completion", "Both display complete", "Both display complete", "PASS"),
        ("UI04", "Network interruption and refresh", "Error then successful refresh", "Error then successful refresh", "PASS"),
    ])
    emit_checks(args.output / "Week_17" / "W17_P23_Simulated_Acceptance_Results.csv", [
        ("U01", "Student submits and sees missing items", "Specific deficiency notice", "Specific deficiency notice", "PASS"),
        ("U02", "Student corrects missing items", "Ready for review", "Ready for review", "PASS"),
        ("U03", "Reviewer verifies; student sees completion", "Complete in both roles", "Complete in both roles", "PASS"),
        ("U04", "Student checks status at 390 px", "Completion visible in mobile viewport", "Completion visible in mobile viewport", "PASS"),
    ])
    (args.output / "Browser_Environment.json").write_text(json.dumps({
        "browser": f"Chrome for Testing {version}",
        "platform": platform.platform(),
        "viewports": ["1380 x 1050", "1380 x 960", "390 x 844"],
        "run_type": "Assistant-operated simulated roles and actual screenshot captures from a compiled Flutter Web build.",
    }, indent=2))
    print("Actual browser workflow and HTTPS screenshots captured.")


if __name__ == "__main__":
    main()
