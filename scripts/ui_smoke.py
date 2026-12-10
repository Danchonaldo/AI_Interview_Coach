"""Headless browser smoke test of the SkillQuest UI.

Requires: backend on :8000 (use LLM_PROVIDER=mock and a temporary DATABASE_URL), `npm run dev`
on :5173, and Python Playwright (not a project dependency: `pip install playwright`).
Usage:  python scripts/ui_smoke.py [--url http://localhost:5173] [--shots DIR]

Flow:
  training:   home -> Training Ground -> setup -> answer -> feedback -> next -> answer
              -> finish early -> results -> history -> home XP (mock earns 0 XP)
  simulation: home -> Boss Interview -> setup -> answer -> no scores on screen
              -> voice answer (Chrome's fake microphone tone, recognised by the mock: labelled
              "[MOCK ...]") -> finish early -> results show scores
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ANSWER = (
    "In my second-year course project the situation was that our team had no clean data. "
    "My task was to prepare it for analysis. I used pandas to remove duplicates and I wrote "
    "SQL queries to join three tables. As a result the report was ready 2 days early."
)
# Anything that would mean an evaluation is shown (the answer counter "0/5000" must not match).
SCORE_ON_SCREEN = re.compile(r"Fix this first|out of 5 for this answer|\d/5(?!\d)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:5173")  # Vite on Windows may bind only [::1]
    ap.add_argument("--shots", default=None, help="directory for screenshots")
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def shot(page, name):
        if shots:
            page.screenshot(path=str(shots / f"{name}.png"), full_page=True)

    chrome = os.getenv("CHROME_PATH") or shutil.which("google-chrome") or None
    with sync_playwright() as p:
        # A fake microphone that plays a tone, granted without a prompt: exercises voice answers.
        media = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
        browser = p.chromium.launch(executable_path=chrome, args=media) if chrome else p.chromium.launch(args=media)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, permissions=["microphone"])
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # ---- training --------------------------------------------------------------------
        page.goto(args.url)
        page.get_by_role("button", name=re.compile(r"^Training Ground")).click()
        page.get_by_role("radio", name=re.compile("Data Analyst")).click()
        page.get_by_role("radio", name="English").click()
        page.get_by_role("radio", name="Junior").click()
        shot(page, "1_setup")
        page.get_by_role("button", name="Start training").click()

        expect(page.get_by_text(re.compile(r"Question 1 of \d+"))).to_be_visible(timeout=60_000)
        page.get_by_label("Your answer").fill(ANSWER)
        page.get_by_role("button", name="Get feedback").click()
        expect(page.get_by_text("Fix this first")).to_be_visible(timeout=60_000)
        shot(page, "2_feedback")

        page.get_by_role("button", name="Next question").click()
        expect(page.get_by_text(re.compile(r"Question 2 of \d+"))).to_be_visible()
        page.get_by_label("Your answer").fill("I am good with data.")
        page.get_by_role("button", name="Get feedback").click()
        expect(page.get_by_text("Fix this first")).to_be_visible(timeout=60_000)

        page.get_by_role("button", name="Finish early").click()
        page.get_by_role("button", name="Finish now").click()
        expect(page.get_by_text(re.compile(r"Overall score, \d+ of \d+"))).to_be_visible(timeout=60_000)
        print("training overall:", page.locator("main .text-8xl").first.inner_text())
        shot(page, "3_results")

        page.get_by_role("link", name="History").click()
        expect(page.get_by_role("heading", name="Your progress")).to_be_visible()
        shot(page, "4_history")

        # XP: +50 for a finished training with a real model; mock sessions earn nothing.
        is_mock = page.request.get(args.url + "/api/health").json()["is_mock"]
        page.goto(args.url + "/#/")
        xp_line = page.get_by_text(re.compile(r"\d+/\d+ XP to level \d+"))
        expect(xp_line).to_be_visible()
        print("home:", xp_line.inner_text())
        if is_mock:
            expect(page.get_by_text("Level 1", exact=True)).to_be_visible()
            if not xp_line.inner_text().startswith("0/200 XP"):
                raise SystemExit("a mock session earned XP")

        # ---- simulation: nothing scored until finish --------------------------------------
        page.goto(args.url + "/#/")
        page.get_by_role("button", name=re.compile(r"^Boss Interview")).click()
        page.get_by_role("button", name="Start the boss interview").click()
        expect(page.get_by_text(re.compile(r"Question 1 of \d+"))).to_be_visible(timeout=60_000)
        page.get_by_label("Your answer").fill(ANSWER)
        page.get_by_role("button", name="Submit answer").click()
        expect(page.get_by_text(re.compile(r"Question 2 of \d+"))).to_be_visible(timeout=60_000)
        main_text = page.locator("main").inner_text()
        if SCORE_ON_SCREEN.search(main_text):
            raise SystemExit("simulation shows an evaluation before finish")
        shot(page, "5_simulation")

        # voice: record, stop, the recognised text lands in the answer box for editing
        page.get_by_role("radio", name="Voice").click()
        page.get_by_role("button", name="Record", exact=True).click()
        expect(page.get_by_role("timer")).to_be_visible()
        page.wait_for_timeout(1500)
        page.get_by_role("button", name="Stop", exact=True).click()
        stt_mock = page.request.get(args.url + "/api/health").json().get("stt_is_mock")
        if stt_mock:
            expect(page.get_by_label("Your answer")).to_have_value(re.compile(r"^\[MOCK"), timeout=30_000)
        else:
            expect(page.get_by_label("Your answer")).to_be_enabled(timeout=30_000)
        page.get_by_role("button", name="Submit answer").click()
        expect(page.get_by_text(re.compile(r"Question 3 of \d+"))).to_be_visible(timeout=60_000)
        session_id = page.url.rsplit("/", 1)[-1]
        questions = page.request.get(f"{args.url}/api/sessions/{session_id}").json()["questions"]
        types = [q["answer"]["input_type"] for q in questions if q["answer"]]
        print("simulation answer types:", types)
        if types != ["text", "voice"]:
            raise SystemExit(f"unexpected answer types {types}")

        page.get_by_role("button", name="Finish early").click()
        page.get_by_role("button", name="Finish now").click()
        expect(page.get_by_text(re.compile(r"Overall score, \d+ of \d+"))).to_be_visible(timeout=60_000)
        shot(page, "6_simulation_results")

        browser.close()
        if errors:
            raise SystemExit(f"page errors: {errors}")
        print("UI SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
