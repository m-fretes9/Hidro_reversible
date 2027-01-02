"""Optional browser regression. Run with a local server and Playwright installed."""
from argparse import ArgumentParser
from csv import DictReader
from math import exp, isclose

from playwright.sync_api import expect, sync_playwright


def inspect(page, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    find = page.locator

    def navigate(name):
        find(f"[data-page={name}]").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    expect(find("#status")).to_have_text("Simulación completada.")
    navigate("day")
    find("#dispatch-interval").select_option("7")
    find("#dispatch-inspect button").click()
    expect(find("#pump-pressure-reading")).to_contain_text("-10,8 %")
    navigate("day")
    find("#edit-day summary").click()
    find("#solve-pump").check()
    find("#dispatch-form button").click()
    expect(find("#system-summary")).to_contain_text("45,15")
    expect(find("#dispatch-interval")).to_have_value("7")
    with page.expect_download() as csv:
        find("#dispatch-export").click()
    assert "loss_head_m" in csv.value.path().read_text(encoding="utf-8")
    find("#dispatch-inspect button").click()
    expect(find("#hq-guide")).to_contain_text("45,152")
    expect(find("#hq-reading")).to_contain_text("-29,75")
    expand = page.get_by_role("button", name="Agrandar Operación hidráulica H–Q")
    expand.press("Enter")
    expect(find("#chart-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(expand).to_be_focused()
    navigate("machine")
    expect(find("#discharge")).to_be_disabled()
    expect(find("#machine-readout")).to_contain_text("efectivo -29,75")
    navigate("day")
    find("#generation-losses").check()
    find("#dispatch-form button").click()
    expect(find("#dispatch-status")).to_contain_text("150,5 MWh")
    find("#pipe-check summary").click()
    expect(find("#pipe-errors li")).to_have_count(3)
    expect(find("#pipe-errors")).to_contain_text("-8,31 %")
    find("#dispatch-interval").select_option("72")
    expect(find("#system-summary")).to_contain_text("74,238")
    with page.expect_download() as csv:
        find("#dispatch-export").click()
    assert "friction_mwh" in csv.value.path().read_text(encoding="utf-8")
    find("#dispatch-inspect button").click()
    expect(find("#hq-guide")).to_contain_text("74,238")
    expect(find("#hq-reading")).to_contain_text("227,4 m")
    navigate("day")
    find("#pipe-length").fill("8500")
    find("#dispatch-inspect button").click()
    expect(find("#dispatch-inspect-status")).to_contain_text("editado")
    find("#dispatch-form button").click()
    expect(find("#dispatch-status")).to_contain_text("rama")
    find("#pipe-length").fill("7500")
    find("#profile").select_option("ramps")
    find("#dispatch-program").fill("00:00 parada\n00:15 generacion 12\n00:30 parada")
    find("#dispatch-upper").fill("1350")
    find("#dispatch-form button").click()
    expect(find("#dispatch-interval")).to_have_value("0")
    navigate("machine")
    clock = find("#day-minute")
    clock.evaluate("el => { el.value=450; el.dispatchEvent(new Event('input')); }")
    expect(find("#inspect-sample")).to_be_disabled()
    clock.evaluate("el => { el.value=150; el.dispatchEvent(new Event('input')); }")
    expect(find("#machine-readout")).to_contain_text("efectivo 2 m³/s")
    find("#inspect-sample").click()
    expect(find("#hq-reading")).to_contain_text("firmado 2 m³/s")
    expect(find("#hq-guide")).to_contain_text("0,204 m")
    expect(find("#hq-reading")).to_contain_text("299,8 m")
    assert not errors, errors


def inspect_blocks(page, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    find = page.locator
    expect(find("#status")).to_have_text("Simulación completada.")
    find("[data-page=blocks]").click()
    flow = find("#discharge")
    flow.fill("18")
    find("#flow-tau").fill("2")
    run = find("#timeline-run")
    status = find("#timeline-status")
    run.click()
    expect(status).to_contain_text("10 s")
    expect(find("#mode")).to_be_disabled()
    flow.fill("22")
    run.click()
    expect(status).to_contain_text("20 s")
    expect(find("#initial_active")).to_have_text("46,7")
    assert find("#timeline-events").input_value().splitlines()[1] == "10 consigna 22"
    expect(find("#block-reading")).to_contain_text("21,973")
    with page.expect_download() as download:
        find("#download").click()
    with download.value.path().open(encoding="utf-8") as stream:
        rows = list(DictReader(stream))
    index = next(i for i, row in enumerate(rows) if float(row["tiempo_s"]) == 12)
    assert float(rows[0]["caudal_m3_s"]) == 18
    assert float(rows[index]["caudal_solicitado_m3_s"]) == 22
    assert isclose(float(rows[index]["caudal_m3_s"]), 22 - 4 / exp(1))
    find("#block-sample").evaluate("(el,i) => { el.value=i; el.dispatchEvent(new Event('input')); }", index)
    expect(find("#block-reading")).to_contain_text("20,528")
    expand = find("#block-flow .expand-chart")
    expand.press("Enter")
    expect(find("#chart-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(expand).to_be_focused()
    find("[data-page=curves]").click()
    expect(find("#hq-reading")).to_contain_text("20,53")
    find("[data-page=machine]").click()
    expect(find("#machine-readout")).to_contain_text("Pedido 22 · efectivo 20,53")
    flow.fill("65")
    advance = find("#advance-3d")
    advance.click()
    expect(status).to_contain_text("125 MW")
    expect(advance).to_contain_text("desde 20 s")
    flow.fill("23")
    advance.click()
    expect(status).to_contain_text("30 s")
    assert "20 consigna 23" in find("#timeline-events").input_value()
    flow.fill("24")
    find("[data-page=day]").click()
    find("#dispatch-interval").select_option("7")
    find("#dispatch-inspect button").click()
    expect(find("#pump-pressure-reading")).to_contain_text("-10,8 %")
    find("[data-page=blocks]").click()
    expect(flow).to_have_value("24")
    expect(find("#mode")).to_have_value("generation")
    expect(find("#block-reading")).to_contain_text("30 s · pedido 23")
    assert find("#block-flow-plot").evaluate("el => el.clientWidth > 240")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    find("#timeline-reset").click()
    expect(flow).to_have_value("18")
    expect(find("#mode")).to_be_enabled()
    assert not errors, errors


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium", help="Optional path to a locally installed Chromium")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium)
        for width, height in ((1280, 900), (375, 800)):
            page = browser.new_page(viewport={"width": width, "height": height})
            inspect(page, f"http://127.0.0.1:{args.port}")
            inspect_blocks(page, f"http://127.0.0.1:{args.port}")
            page.close()
            print(f"Despacho y bloques verificados en {width} × {height}")
        browser.close()
