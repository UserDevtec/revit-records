"""Check the standalone WebGL element list against C# for the synthetic probes."""

from pathlib import Path
import os, sys
from playwright.sync_api import sync_playwright
from tools.validation.validate_filters import CASES, read


def check(root, out):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=os.environ.get("PLAYWRIGHT_CHANNEL"),
            headless=True,
            args=["--enable-unsafe-swiftshader"],
        )
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        checked = 0
        for name in CASES:
            page.goto((out / name / "webgl.html").resolve().as_uri())
            references = [root / (name + ".filters.json")]
            if name == "Gallery":
                references.extend(root / f"Gallery.view{i}.json" for i in range(2, 5))
            for path in references:
                reference = read(path)
                page.locator("#graphicsView").select_option(value=str(reference["id"]))
                ids = page.locator("#list .row small").all_text_contents()
                actual = sorted(int(text.removeprefix("#")) for text in ids)
                if actual != reference["visible"] or errors:
                    raise ValueError(f"{path.name} {actual} {errors}")
                page.locator("#reset").click()
                if page.locator("#list .row").count() != 5:
                    raise ValueError(f"Reset failed for {path.name}")
                checked += 1
        browser.close()
        print(checked, "view inventories matched C#")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:3]))
