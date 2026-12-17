"""Exercise the installed application's local web contract with a real browser.

Run after pip install . playwright and python -m playwright install chromium.
Uses only a loopback URL. Test artifacts live in a temporary directory.
"""

from __future__ import annotations

import argparse
import json
import threading
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from inkproof import Report, sufficient_window
from inkproof.webapp import server

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/inkproof/demo/relay.png"


@contextmanager
def start():
    with server(0) as app:
        task = threading.Thread(target=app.serve_forever, daemon=True)
        task.start()
        try:
            yield f"http://127.0.0.1:{app.server_port}/"
        finally:
            app.shutdown()
            task.join(timeout=2)


def exercise(browser, url, directory, screenshots=None):
    page = browser.new_page(viewport={"width": 1440, "height": 930}, accept_downloads=True)
    page.set_default_timeout(12000)
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))

    def el(name):
        return page.locator("#" + name)

    def click(name):
        el(name).click()

    def record_view(name):
        if not screenshots:
            return
        page.evaluate("document.fonts.ready")
        page.screenshot(
            path=screenshots / (name + ".jpg"),
            type="jpeg",
            quality=94,
            animations="disabled",
        )

    def download(name):
        with page.expect_download() as result:
            click(name)
        item = result.value
        target = directory / item.suggested_filename
        item.save_as(target)
        return target

    page.goto(url + "#challenge")
    expect(el("modal")).to_be_visible()
    click("reveal")
    for i, (a, b) in enumerate(
        [
            ("Flagged", "Supported"),
            ("Supported", "Supported"),
            ("Flagged", "Flagged"),
            ("Supported", "Flagged"),
        ]
    ):
        page.locator(f"[data-trial='{i}']").click()
        expect(el("aOutcome")).to_contain_text(a)
        expect(el("bOutcome")).to_contain_text(b)
    record_view("relay-transfer")
    click("blink")
    click("proofA3")
    expect(el("kept")).to_have_text("15 of 81 pixels visible")
    record_view("relay-proof")
    crop0 = json.loads(download("saveProof").read_text())
    click("trim")
    expect(el("proofHeading")).to_have_text("One way to break the preference")
    expect(el("saveProof")).to_be_disabled()
    click("tolerate")
    crop4 = json.loads(download("saveProof").read_text())
    click("closeModal")
    expect(el("progress")).to_have_text("0 of 24 reviewed")
    record_view("workbench")
    for mode in ("overlay", "heat", "text", "source"):
        button = page.locator(f"[data-view='{mode}']")
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
    page.locator("[data-reading='1']").click()
    click("edit")
    expect(el("editText")).to_have_value(".147")
    click("saveEdit")
    expect(el("progress")).to_have_text("1 of 24 reviewed")
    click("undo")
    expect(el("progress")).to_have_text("0 of 24 reviewed")
    click("redo")
    click("recheck")
    expect(el("modalTitle")).to_have_text("Edited reading", timeout=30000)
    # The scan still contains a doubtful mark even after a correct edit.
    expect(el("modalContent")).to_contain_text("Undecided")
    recheck = Report.read(download("saveCheck"))
    assert recheck.replay()["pages"] == 1
    assert recheck["summary"]["flag"] == 0
    revised = next(f for f in recheck.findings if f["ids"] == ["r3c2"])
    assert revised["status"] == "abstain" and "faint" in revised["evidence"]["warnings"]
    click("closeModal")
    click("export")
    original = Report.read(download("opt-json"))
    assert original.replay(SOURCE)["witnesses"] > 0
    target = next(i for i in original.findings if i["ids"] == ["r3c2"])
    for t, cert in [(0, crop0), (4, crop4)]:
        actual = sufficient_window(target["evidence"]["comparison"], tolerance=t)
        assert actual["certificate"] == cert
    changes = json.loads(download("opt-claims").read_text())
    assert original.transcription() == changes
    assert next(w for w in changes["pages"][0]["words"] if w["id"] == "r3c2")["text"] == ".147"
    assert [event["action"] for event in original["reviews"]] == ["edit", "undo", "redo"]
    patch = json.loads(download("opt-witness").read_text())
    assert patch["labels"] == ["147", ".147"]
    archive = download("opt-archive")
    assert "connect-src 'none'" in archive.read_text()
    click("closeModal")
    click("open")
    el("inputPage").set_input_files(ROOT / "examples/text-layer/worksheet.pdf")
    click("submitFile")
    expect(el("modal")).not_to_be_visible(timeout=30000)
    expect(el("filter")).to_contain_text("Flagged (1)")
    expect(el("title")).to_contain_text("worksheet.pdf")
    click("open")
    el("inputPage").set_input_files(ROOT / "examples/science/record.png")
    el("inputClaims").set_input_files(ROOT / "examples/science/claims.json")
    click("submitFile")
    expect(el("modal")).not_to_be_visible(timeout=30000)
    expect(el("filter")).to_contain_text("Flagged (7)")
    expect(el("progress")).to_have_text("0 of 10 reviewed")
    record_view("science")
    for width in (1440, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 880})
        expect(el("page")).to_be_visible()
        try:
            page.wait_for_function("document.body.scrollWidth <= window.innerWidth", timeout=2000)
        except Exception:
            print(
                "Page overflow at",
                width,
                page.locator("body").evaluate("""
                body => [body.scrollWidth, window.innerWidth,
                  [...body.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1
                    && getComputedStyle(e).visibility==='visible' && e.clientWidth>0)
                    .slice(0,15).map(e=>[e.id,e.className,e.scrollWidth,e.clientWidth,
                       Math.round(e.getBoundingClientRect().right)])]
            """),
            )
            raise
    for request in requests:
        assert request.startswith((url, "blob:", "data:")), request
    # Reopen the downloaded bytes through an in-memory route. Any network
    # request from this point indicates the static export isn't standalone.
    preview = url + "review"
    page.route(
        preview, lambda route: route.fulfill(content_type="text/html", body=archive.read_bytes())
    )
    requests.clear()
    page.goto(preview)
    expect(el("progress")).to_have_text("1 of 24 reviewed")
    expect(el("title")).to_have_text("Relay calibration")
    click("open")
    expect(el("inputClaims")).not_to_be_attached()
    expect(el("modalContent")).to_contain_text("Open a saved InkProof JSON report")
    click("closeModal")
    assert [r for r in requests if not r.startswith(("blob:", "data:"))] == [preview], requests
    # Check the published historical source, including the masked prediction.
    archive_page = url + "aberdeen.html"
    page.route(
        archive_page,
        lambda route: route.fulfill(
            content_type="text/html", body=(ROOT / "docs/aberdeen.html").read_bytes()
        ),
    )
    page.set_viewport_size({"width": 1400, "height": 900})
    page.goto(archive_page + "#challenge")
    expect(el("fHeading")).to_have_text("Two readers, one dash")
    expect(el("fNote")).to_contain_text("0.584")
    record_view("before")
    click("fAdvance")
    expect(el("fHeading")).to_have_text("A point in the gap")
    record_view("forecast")
    prediction = json.loads(download("saveForecast").read_text())
    reference = json.loads((ROOT / "examples/aberdeen/forecast.json").read_text())
    reference.pop("masked_page_sha256")
    assert prediction == reference
    click("fAdvance")
    expect(el("fNote")).to_contain_text("028·0")
    record_view("unmasked")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(el("fRight")).to_be_visible()
    assert el("modal").evaluate("dialog=>dialog.scrollWidth<=dialog.clientWidth+1")
    record_view("unmasked-mobile")
    click("fAdvance")
    expect(el("kept")).to_have_text("27 of 156 pixels visible")
    click("closeModal")
    expect(el("evidence")).to_contain_text("A point read as a dash")
    record_view("historical-mobile")
    page.set_viewport_size({"width": 1440, "height": 940})
    record_view("historical")
    # Exercise an actual high-confidence omission, its controlled fading
    # experiment, and both a path witness and its matching barrier.
    page.goto(url)
    click("open")
    page.locator('[data-case="wells"]').click()
    expect(el("caseHeading")).to_have_text("Is the reading complete?", timeout=45000)
    expect(el("caseWords")).to_contain_text("0.99934")
    record_view("wells")
    page.get_by_role("button", name="Uncover the scan").click()
    expect(el("inkFinding")).to_contain_text("Flagged")
    click("weak")
    expect(el("scoreReadings")).to_contain_text("0.99945")
    expect(el("inkFinding")).to_contain_text("Supported")
    click("wellMargin")
    expect(el("inkFinding")).to_contain_text("Flagged")
    expect(el("contrastNote")).to_contain_text("112 white pixels")
    record_view("wells-margin")
    click("erased")
    expect(el("inkFinding")).to_contain_text("Supported")
    page.locator('[data-scene="2"]').click()
    expect(el("caseWords")).to_contain_text("planted")
    record_view("wells-missed")
    page.locator('[data-scene="3"]').click()
    expect(el("walkStatus")).to_contain_text("39 of 39")
    click("sealPaper")
    expect(el("walkStatus")).to_contain_text("All 39 sealed")
    click("resetPaper")
    el("walk").focus()
    page.keyboard.press("Space")
    expect(el("walkStatus")).to_contain_text("1 pixel darkened")
    click("agreePaths")
    expect(el("walkStatus")).to_contain_text("3 paths")
    expect(el("strongNote")).to_be_visible()
    record_view("wells-paths")
    for width in (800, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        for step in range(4):
            page.locator(f'[data-scene="{step}"]').click()
            assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1"), (width, step)
    click("caseOpen")
    expect(el("pageNo")).to_contain_text("Page 2")
    expect(el("evidence")).to_contain_text("An incorrect support")
    assert not errors, errors
    print(
        "UI passed. Transfer, page views, edit, undo, redo, recheck, eight downloads, PDF, "
        "JSON, layout, four widths, offline HTML, masked archive and source replay."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Write example views to a new directory")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True)
    with start() as app_url, TemporaryDirectory() as output, sync_playwright() as p:
        with p.chromium.launch() as chromium:
            exercise(chromium, app_url, Path(output), args.screenshots)
