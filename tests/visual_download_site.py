"""Exercise the public website in a real Chromium browser, without downloads."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SITE = (ROOT / "docs/index.html").as_uri()
BASE = "https://github.com/0PeterAdel/free-device-to-mcp/releases/download/v0.3.5-preview.1/"
OUT = ROOT / "visual-results"


def box(page, selector):
    result = page.locator(selector).bounding_box()
    assert result is not None, selector
    return result


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce")
        # Use only the local website and local walkthrough asset. Never fetch
        # release EXEs or depend on the external promo video in this test.
        page.route("https://**/*", lambda route: route.abort())
        page.goto(SITE)
        trigger = page.locator("#arch-trigger")
        options = page.locator("#arch-options")
        download = page.locator("#windows-download")
        expect(trigger).to_be_visible()
        expect(page.locator("#windows-arch")).to_be_hidden()
        expect(download).to_have_attribute("href", BASE + "FreeMCP-Setup-win-x64.exe")
        assert box(page, ".hero .intro")["x"] + box(page, ".hero .intro")["width"] <= box(page, ".hero .preview")["x"]
        actions = page.locator(".platform-action").all()
        positions = [item.bounding_box() for item in actions]
        assert len(positions) == 3 and all(positions)
        assert max(p["y"] for p in positions) - min(p["y"] for p in positions) < 2, positions
        assert max(p["height"] for p in positions) - min(p["height"] for p in positions) < 2, positions

        trigger.click()
        expect(options).to_be_visible()
        expect(trigger).to_have_attribute("aria-expanded", "true")
        page.screenshot(path=OUT / "site-themed-picker.png")
        options.get_by_role("option", name="ARM-based PC (ARM64)").click()
        expect(options).to_be_hidden()
        expect(download).to_have_attribute("href", BASE + "FreeMCP-Setup-win-arm64.exe")
        expect(trigger).to_be_focused()
        trigger.press("ArrowDown")
        page.keyboard.press("End")
        page.keyboard.press("Enter")
        expect(download).to_have_attribute("href", BASE + "FreeMCP-Setup-win-x86.exe")
        trigger.click()
        page.keyboard.press("Escape")
        expect(options).to_be_hidden()
        expect(trigger).to_be_focused()
        trigger.click()
        page.locator("#download h2").click()
        expect(options).to_be_hidden()

        video = page.locator("#install-video")
        expect(video).not_to_have_attribute("controls", "")
        expect(video).not_to_have_attribute("autoplay", "")
        assert video.evaluate("el => el.muted && el.loop && !el.controls && el.paused")
        # With normal motion enabled, the actual local MP4 must remain at
        # its first frame until scrolling it into view, then advance.
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function("document.getElementById('install-video').getBoundingClientRect().top >= innerHeight")
        page.emulate_media(reduced_motion="no-preference")
        page.wait_for_function("document.getElementById('install-video').paused")
        assert video.evaluate("el => el.currentTime === 0")
        video.scroll_into_view_if_needed()
        page.wait_for_function("document.getElementById('install-video').readyState >= 2 || document.getElementById('install-video').error !== null", timeout=30000)
        assert video.evaluate("el => el.error === null"), video.evaluate("el => ({error:el.error?.message,code:el.error?.code,ready:el.readyState,source:el.currentSrc})")
        page.wait_for_function("""() => {
            const v = document.getElementById('install-video');
            return !v.paused && v.currentTime > 0;
        }""", timeout=30000)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function("document.getElementById('install-video').paused")
        # Re-entering the section resumes playback; reduced motion stops it.
        video.scroll_into_view_if_needed()
        page.wait_for_function("!document.getElementById('install-video').paused", timeout=30000)
        page.emulate_media(reduced_motion="reduce")
        page.wait_for_function("document.getElementById('install-video').paused")
        expect(video.locator("source")).to_have_attribute("src", "images/freemcp-installation.mp4")
        assert box(page, ".install-walkthrough .steps")["x"] + box(page, ".install-walkthrough .steps")["width"] <= box(page, ".install-demo")["x"]
        assert box(page, ".install-demo")["y"] > box(page, ".command-box")["y"]
        page.locator("#connect").scroll_into_view_if_needed()
        page.screenshot(path=OUT / "site-installation-walkthrough.png")

        page.set_viewport_size({"width": 390, "height": 844})
        assert box(page, ".install-walkthrough .steps")["y"] < box(page, ".install-demo")["y"]
        assert box(page, ".hero .intro")["y"] < box(page, ".hero .preview")["y"]
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.locator("#connect").scroll_into_view_if_needed()
        page.screenshot(path=OUT / "site-installation-mobile.png")
        browser.close()
    print("PASS: themed picker, release URLs, keyboard, aligned actions, desktop and mobile walkthrough")


if __name__ == "__main__":
    main()
