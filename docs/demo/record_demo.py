"""Record the demonstration video (demo.webm) and README preview (demo.gif).

    cd dashboard/web && npm run build && npm run preview    # in another terminal
    pip install playwright pillow
    playwright install ffmpeg
    python docs/demo/record_demo.py

Uses the installed Google Chrome.
"""
from __future__ import annotations

import io
import shutil
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

URL = "http://127.0.0.1:4173"
OUT = Path(__file__).resolve().parent
SIZE = {"width": 1280, "height": 800}

# (tab, caption, pixels to scroll, caption after scrolling)
SCENES = [
    ("Revenue retention", "Revenue retention at a glance (synthetic data)", 450, "Trends, expansion and revenue breakdown"),
    ("Channels", "Which channels bring valuable customers?", 300, "Retention, value and cost by channel"),
    ("Account health", "Who is at risk, and why?", 250, "Drivers behind one account's risk score"),
    ("Decision simulator", "Does the intervention pay for itself?", 350, "Best accounts to offer it to"),
    ("Models and real data", "Every model is compared with a baseline", 350, "Real GA4 sample, kept separate"),
]

def caption(page: Page, text: str) -> None:
    page.evaluate(
        """text => {
            let box = document.getElementById('demo-caption');
            if (!box) {
                box = document.createElement('div');
                box.id = 'demo-caption';
                box.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:999999;'
                    + 'background:#191919;color:#fff;padding:12px 22px;border-radius:8px;'
                    + 'font:600 18px system-ui,sans-serif;white-space:nowrap';
                document.body.appendChild(box);
            }
            box.textContent = text;
        }""",
        text,
    )


def scroll(page: Page, pixels: int) -> None:
    page.mouse.move(760, 400)
    for _ in range(12):
        page.mouse.wheel(0, pixels / 12)
        page.wait_for_timeout(70)


def main() -> None:
    frames: list[Image.Image] = []

    def snap(page: Page) -> None:
        image = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        frames.append(image.resize((960, 600), Image.LANCZOS))

    with tempfile.TemporaryDirectory() as videos, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        context = browser.new_context(viewport=SIZE, record_video_dir=videos, record_video_size=SIZE)
        page = context.new_page()
        page.goto(URL)
        page.get_by_text("Net Revenue Retention").wait_for(timeout=120_000)
        for name, first, pixels, second in SCENES:
            page.get_by_role("button", name=name, exact=True).click()
            page.wait_for_timeout(800)
            caption(page, first)
            page.wait_for_timeout(2500)
            snap(page)
            scroll(page, pixels)
            caption(page, second)
            page.wait_for_timeout(2500)
            snap(page)
            scroll(page, -pixels * 2)
        video = page.video
        context.close()
        shutil.copy(video.path(), OUT / "demo.webm")
        browser.close()

    frames[0].save(OUT / "demo.gif", save_all=True, append_images=frames[1:], duration=2200, loop=0, optimize=True)
    for name in ("demo.webm", "demo.gif"):
        print(name, f"{(OUT / name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
