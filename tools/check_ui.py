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

    # Exercise the pair anonymously before reviewing the normal report.
    import check_leading

    page.goto(url + "#twins")
    expect(el("twMain")).to_contain_text("Which 487")
    expect(el("twMain")).to_contain_text("0.99984")
    expect(el("twMain")).to_contain_text("0.99971")
    record_view("twins-choice")
    page.get_by_role("button", name="Reopen B").click()
    expect(el("twMain")).to_contain_text("B has a leading point")
    expect(el("twMain")).to_contain_text("4 conflicts")
    assert page.locator(".twReading canvas").evaluate_all(
        "(els)=>els.length===2 && els.every(c=> c.clientHeight<=c.parentElement.clientHeight+1 && c.clientWidth<=c.parentElement.clientWidth+1)"
    )
    record_view("twins-fields")
    click("twNext")
    expect(el("twVerdict")).to_contain_text("126")
    first = json.loads(download("twExport").read_text())
    assert check_leading.check(first, (ROOT / "examples/487/crop-B.gray").read_bytes())[
        "minimum_checked"
    ]
    el("twSlider").fill("4")
    expect(el("twVerdict")).to_contain_text("A digit can fit")
    el("twSlider").fill("2")
    el("twCollapse").check()
    expect(el("twVerdict")).to_contain_text("A digit can fit")
    el("twCollapse").uncheck()
    expect(el("twVerdict")).to_contain_text("126")
    record_view("twins-minimum")
    click("twNext")
    expect(el("twAlert")).to_contain_text("75,07")
    click("twOwnership")
    expect(el("twAlert")).to_contain_text("Abstain")
    expect(el("twTable").locator(".inside")).to_have_count(3)
    record_view("twins-ownership")
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        for step in range(4):
            page.locator(f"[data-tw-step='{step}']").click()
            assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1"), (width, step)
    page.set_viewport_size({"width": 1440, "height": 930})
    page.locator("[data-tw-step='1']").click()
    click("twField1")
    expect(el("ptStatus")).to_contain_text("·487")
    export = json.loads(download("ptSave").read_text())
    assert export["origin"]["box"] == [799, 848, 855, 880] and export["position"] == 0
    el("ptAudit").locator("summary").click()
    expect(el("ptStartNote")).to_contain_text("126 of 1792 pixels")
    stroke = json.loads(download("ptStartExport").read_text())
    assert stroke == first
    el("ptCase").select_option("pair-rule")
    expect(el("ptStatus")).to_contain_text("Check the border")
    expect(el("ptOwnerNote")).to_contain_text("115 certain ink pixels")
    page.set_viewport_size({"width": 390, "height": 844})
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    record_view("challenge-mobile")
    page.set_viewport_size({"width": 1440, "height": 930})
    page.get_by_role("button", name="Back to 487").click()
    expect(el("twMain")).to_contain_text("Which 487")
    click("closeModal")

    # Keep the narrow center fixed. Recompute and export the solver output
    # using each active source rectangle, never the recorded OCR string.
    from inkproof.inspection import inspect_point

    page.goto(url + "#aperture")
    expect(el("ptContextTitle")).to_have_text("Original crop · PP-OCRv6 reads 7,1 · 0.99231")
    expect(el("ptContextNote")).not_to_contain_text("7,18")
    record_view("aperture-original")
    case = "f069ac074d9b533d7b520eaa1b251640.png"
    original_bytes = download("ptSave").read_bytes()
    original = json.loads(original_bytes)
    original_crop = ROOT / "benchmarks/gazette-confirm/blind/images" / case
    assert original["origin"]["box"] == [2620, 5388, 2746, 5443]
    assert (
        original["sha256"] == inspect_point(original_crop, [0, 0, 126, 55], 3, budget=2)["sha256"]
    )
    initial_width = el("ptSource").get_attribute("width")
    click("ptWiden")
    expect(el("ptWiden")).to_have_attribute("aria-pressed", "true")
    expect(el("ptContextTitle")).to_contain_text("7,18 · 0.99566")
    expect(el("ptContextNote")).to_contain_text("Original 7,1")
    assert el("ptSource").get_attribute("width") == initial_width == "180"
    record_view("aperture-revealed")
    expanded = json.loads(download("ptSave").read_bytes())
    assert expanded["origin"] == {**original["origin"], "box": [2593, 5388, 2773, 5443]}
    expanded_crop = ROOT / "benchmarks/results/attribution/context/images" / case
    match = inspect_point(expanded_crop, [0, 0, 180, 55], 3, budget=2)
    assert expanded == {**match, "origin": expanded["origin"]}
    click("ptWiden")
    assert download("ptSave").read_bytes() == original_bytes
    # Inspect the cut independently of OCR and export a sparse witness.
    import check_aperture
    from PIL import Image

    expect(el("apLine")).to_contain_text("Inspect right edge")
    click("apToggle")
    expect(el("apBoard")).to_be_visible()
    expect(el("apOutcome")).to_contain_text("7,1")
    expect(el("apRule")).to_contain_text("646 of 9900 samples")
    expect(el("ptSave")).to_be_hidden()
    for key, word in [("paper", "7,1"), ("left", "7,1"), ("right", "7,18"), ("wide", "7,18")]:
        page.locator(f'[data-view="{key}"]').click()
        expect(el("apOutcome")).to_have_text("PP-OCRv6 reads " + word)
    expect(el("apScores")).to_contain_text("Window 0.9161")
    evidence = json.loads(download("apExport").read_bytes())
    with Image.open(expanded_crop) as im:
        assert check_aperture.check(evidence, im.tobytes())["minimum_proved"]
    record_view("aperture-646")
    click("apRival")
    expect(el("apKey")).to_contain_text("Remove ink")
    click("apLeft")
    expect(el("apExport")).to_be_hidden()
    expect(el("apSubset")).to_be_disabled()
    click("apRight")
    expect(el("apExport")).to_be_visible()
    page.set_viewport_size({"width": 360, "height": 780})
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    page.set_viewport_size({"width": 1440, "height": 930})
    click("apToggle")
    expect(el("ptSave")).to_be_visible()
    expect(el("ptWiden")).to_have_attribute("aria-pressed", "false")
    click("ptNext")
    expect(el("ptContextTitle")).to_contain_text("745,1 · 0.95875")
    click("ptWiden")
    expect(el("ptContextTitle")).to_contain_text("7451 · 0.99984")
    expect(el("ptContextNote")).to_contain_text("Reference 745,1")
    record_view("aperture-counterexample")
    click("apToggle")
    expect(el("apOutcome")).to_have_text("PP-OCRv6 reads 7451")
    for key in ("paper", "left", "right"):
        page.locator(f'[data-view="{key}"]').click()
        expect(el("apOutcome")).to_have_text("PP-OCRv6 reads 745,1")
    expect(el("apExport")).to_be_hidden()
    click("apToggle")
    page.set_viewport_size({"width": 360, "height": 780})
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    click("ptNext")
    expect(el("ptContextTitle")).to_contain_text("4,2 · 0.90531")
    click("ptWiden")
    expect(el("ptContextTitle")).to_contain_text("4,28 · 0.98648")
    expect(el("ptError")).to_be_empty()
    click("closeModal")
    page.set_viewport_size({"width": 1440, "height": 930})

    page.goto(url + "#challenge")
    expect(el("modal")).to_be_visible()
    expect(el("modalContent")).to_contain_text("Apple Vision")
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
    # A static report can inspect a user image without uploading it.
    click("ptQuick")
    expect(el("ptStatus")).to_contain_text("9.7727")
    expect(el("ptRows").locator("button")).to_have_count(6)
    record_view("positions")
    click("ptMask")
    expect(el("ptMask")).to_have_attribute("aria-pressed", "true")
    click("ptDelta")
    el("ptRows").get_by_role("button", name="No point", exact=False).click()
    expect(el("ptDetail")).to_contain_text("Remove 0 · Add 4 · No separate point")
    low_bytes = download("ptSave").read_bytes()
    low = json.loads(low_bytes)
    source = ROOT / "benchmarks/atmosphere/images/ussa-097.png"
    assert low == inspect_point(source, [741, 448, 849, 473], 5)
    el("ptBudget").fill("4")
    expect(el("ptStatus")).to_contain_text("2 readings fit")
    el("ptCase").select_option("quarter")
    expect(el("ptStatus")).to_contain_text("2 readings fit")
    record_view("ambiguous")
    pale = json.loads(download("ptSave").read_bytes())
    assert pale == inspect_point(
        ROOT / "benchmarks/corpus/images/quarter-18.png",
        [1213, 1325, 1269, 1357],
        3,
        budget=2,
        style="raised",
        pale=True,
        drift=2,
    )
    page.set_viewport_size({"width": 360, "height": 780})
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    el("ptFile").set_input_files(str(source))
    expect(el("ptApply")).to_be_disabled()
    for i, num in enumerate([741, 448, 108, 25]):
        el(f"ptCoord{i}").fill(str(num))
    expect(el("ptApply")).to_be_enabled()
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    click("ptApply")
    expect(el("ptPicker")).to_be_hidden()
    el("ptDigits").select_option("5")
    assert download("ptSave").read_bytes() == low_bytes
    expect(el("ptError")).to_be_empty()
    click("ptWiden")
    assert json.loads(download("ptSave").read_bytes()) == inspect_point(
        source, [729, 448, 861, 473], 5
    )
    click("ptWiden")
    assert download("ptSave").read_bytes() == low_bytes
    click("apToggle")
    expect(el("apScores")).to_contain_text("No recognition")
    click("apToggle")
    assert download("ptSave").read_bytes() == low_bytes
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
    expect(el("fHeading")).to_have_text("Three readers, one dash")
    expect(el("fNote")).to_contain_text("0.584")
    expect(el("fNote")).to_contain_text("0.971")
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
    expect(el("fNote")).to_contain_text("0.933")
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
    # The Birr trial tests a real common reading, then changes replicated samples.
    birr_url = url + "birr.html"
    page.route(
        birr_url,
        lambda route: route.fulfill(
            content_type="text/html", body=(ROOT / "docs/birr.html").read_bytes()
        ),
    )
    page.goto(birr_url + "#challenge")
    expect(el("caseHeading")).to_have_text("Three readers agree")
    expect(el("caseWords")).to_contain_text("Apple Vision")
    expect(el("caseWords")).to_contain_text("0.99944")
    record_view("birr-claim")
    page.get_by_role("button", name="Uncover the entry").click()
    expect(el("caseWords")).to_contain_text("·197")
    record_view("birr-reveal")
    page.locator('[data-birr="2"]').click()
    expect(el("birrWinner")).to_have_text("Blank wins")
    expect(el("birrAfter")).to_have_text("−1,282")
    click("usePaper")
    expect(el("birrWinner")).to_have_text("Point wins")
    click("paperEdits")
    expect(el("birrAfter")).to_have_text("−2,287")
    assert json.loads(download("caseActions button.dark").read_bytes()) == json.loads(
        (ROOT / "examples/birr/samples-paper.json").read_bytes()
    )
    record_view("birr-samples")
    click("undoGrid")
    expect(el("birrAfter")).to_have_text("+50,065")
    page.set_viewport_size({"width": 360, "height": 780})
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    click("caseOpen")
    expect(el("evidence")).to_contain_text("A missed decimal point")
    click("rankReadings")
    expect(el("rankResult")).to_have_text("Undecided")
    expect(el("rankPicture")).to_contain_text("Rendered · 197")
    click("closeModal")
    click("birrStudy")
    expect(el("birrWinner")).to_have_text("Blank wins")
    click("closeModal")
    page.set_viewport_size({"width": 1440, "height": 940})
    page.goto(url)
    click("rankReadings")
    expect(el("rankResult")).to_contain_text("Preferred in this set")
    el("rankInput").fill("147\n1.47\n14.7\n.147")
    click("runRank")
    expect(el("rankMessage")).to_contain_text("Separate test")
    expect(el("rankResult")).to_contain_text(".147")
    page.locator('[data-rank="1"]').click()
    expect(el("rankPicture")).to_contain_text("Rendered · 147")
    ranked = json.loads(download("saveRank").read_bytes())
    assert ranked["decision"] == ".147" and ranked["minimum_changes"]["lower"] == 3
    el("rankInput").fill(".147\n.147")
    click("runRank")
    expect(el("rankMessage")).to_contain_text("different numeric strings")
    assert el("rankSet").inner_text() == ""
    click("closeModal")
    # Check an actual random reservation before revealing its claim. A
    # retry must keep the same pending field. Use unknown, never a scripted
    # claim of independent human review.
    from inkproof.spotcheck import SpotCheck

    click("spotButton")
    el("tolerance").fill("1")
    expect(el("estimate")).to_contain_text("19 of 24")
    click("lockPlan")
    expect(el("revealSpot")).to_be_enabled()
    assert not el("spotLiteral").count()
    snapshot = Report.read(download("saveSpot"))
    snapshot.replay(SOURCE)
    first_draw = SpotCheck(snapshot).status()["pending"]
    assert first_draw["action"] == "random"
    click("closeModal")
    click("spotButton")
    expect(el("revealSpot")).to_be_enabled()
    assert SpotCheck(Report.read(download("saveSpot"))).status()["pending"] == first_draw
    click("revealSpot")
    expected = next(w["text"] for w in snapshot["pages"][0]["words"] if w["id"] == first_draw["id"])
    expect(el("spotLiteral")).to_have_text(expected)
    page.locator('[data-verdict="unclear"]').click()
    expect(el("spotStatus")).to_contain_text("in progress")
    record_view("spot-check")
    judged = Report.read(download("saveSpot"))
    assert SpotCheck(judged).status()["unclear"] == 1
    click("drawNext")
    second = Report.read(download("saveSpot"))
    assert SpotCheck(second).status()["pending"]["id"] != first_draw["id"]
    page.set_viewport_size({"width": 360, "height": 790})
    click("revealSpot")
    assert el("modal").evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    click("closeModal")
    page.set_viewport_size({"width": 1440, "height": 940})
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
    click("open")
    el("inputPage").set_input_files(ROOT / "src/inkproof/demo/wells.tif")
    el("inputClaims").set_input_files(ROOT / "examples/wells/claims.json")
    el("profile").select_option("guarded")
    expect(el("profileHint")).to_contain_text("faint marks")
    click("submitFile")
    expect(el("modal")).not_to_be_visible(timeout=60000)
    page.set_viewport_size({"width": 1440, "height": 940})
    el("search").fill("5.87")
    row = page.locator("#queue [data-key]").filter(has_text="Row 14 · C4")
    row.click()
    expect(el("evidence")).to_contain_text("The stroke is open")
    click("otherTest")
    click("changeTest")
    expect(el("testLabel")).to_contain_text("Barrier")
    click("closeModal")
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
