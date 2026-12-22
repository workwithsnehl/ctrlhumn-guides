"""Capture only the public fictional Sheets identified by the validated jobs."""
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

jobs_dir = Path("capture-jobs")
captures_dir = Path("captures")

def pending_jobs():
    jobs = []
    for path in sorted(jobs_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        slug = data.get("slug")
        sheet_id = data.get("sheet_id")
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9-]{1,70}", slug) or path.stem != slug:
            raise ValueError("Invalid job slug")
        if not isinstance(sheet_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,150}", sheet_id):
            raise ValueError("Invalid spreadsheet identifier")
        if any(type(data.get(gid)) is not int or data[gid] < 0 for gid in ("input_gid", "result_gid")):
            raise ValueError("Invalid tab identifier")
        folder = captures_dir / slug
        if (folder / "input.jpg").is_file() and (folder / "result.jpg").is_file():
            continue
        jobs.append((path, data))
    return jobs

def capture(page, sheet_id, gid, name, output):
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit?gid={gid}#gid={gid}"
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.get_by_text(name, exact=True).first.wait_for(state="visible", timeout=60000)
    page.get_by_text("View only", exact=True).first.wait_for(state="visible", timeout=20000)
    if "CTRLHUMN - " not in page.title() or f"gid={gid}" not in page.url:
        raise RuntimeError("Unexpected document or tab; no screenshot saved")
    # Sheets uses a canvas; give it a short settling period after UI readiness.
    page.wait_for_timeout(1800)
    # Clip out profile/share/sign-in controls at the right of the viewport.
    page.screenshot(path=str(output), type="jpeg", quality=92,
                    clip={"x": 0, "y": 0, "width": 850, "height": 680})

def main():
    jobs = pending_jobs()
    if not jobs:
        print("No pending capture jobs.")
        return
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for _, job in jobs[:4]:
                folder = captures_dir / job["slug"]
                folder.mkdir(parents=True, exist_ok=True)
                ctx = browser.new_context(viewport={"width": 1363, "height": 936},
                                          locale="en-US", device_scale_factor=1)
                try:
                    page = ctx.new_page()
                    capture(page, job["sheet_id"], job["input_gid"], "Sample Inputs", folder/"input.tmp.jpg")
                    capture(page, job["sheet_id"], job["result_gid"], "AI Result", folder/"result.tmp.jpg")
                    (folder/"input.tmp.jpg").replace(folder/"input.jpg")
                    (folder/"result.tmp.jpg").replace(folder/"result.jpg")
                    print("Captured both sample tabs:", job["slug"])
                finally:
                    ctx.close()
        finally:
            browser.close()

if __name__ == "__main__":
    main()
