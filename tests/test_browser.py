"""The built web page in a real browser: keyboard only, and at phone size. Made-up data.

Uses Google Chrome with a new, empty profile. Skipped if Chrome or Node is missing.
It saves only to the release test database, on a fresh copy of the case each run.
"""

import shutil
import socket
import subprocess
import threading
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
import uvicorn
from echocase_agents import lessons
from echocase_agents.workflow import postgres_saver
from echocase_api.app import create_app
from echocase_api.investigations import Investigator
from playwright.sync_api import Error, expect, sync_playwright

from tests.test_api_screens import CONTENT
from tests.test_investigate_button import replies
from tests.test_release import URL, copy_case, prepared  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        try:
            chrome = playwright.chromium.launch(channel="chrome")
        except Error:
            pytest.skip("Google Chrome is not installed")
        yield chrome
        chrome.close()


@pytest.fixture(scope="module")
def site(prepared):  # noqa: F811
    pnpm = shutil.which("pnpm")
    if not pnpm:
        pytest.skip("pnpm is not installed")
    for step in (["install", "--frozen-lockfile"], ["build"]):  # a fresh copy has neither
        subprocess.run([pnpm, *step], cwd=WEB, check=True, capture_output=True)
    shop = f"m-ui-{uuid.uuid4().hex[:8]}"
    copy_case(shop)
    content = {**CONTENT, "version": 1, "expires_on": str(date.today() + timedelta(days=90))}
    with psycopg.connect(URL) as db:
        lesson = lessons.save_draft(db, f"T-{uuid.uuid4().hex[:8]}", content, policy_version=1,
                                    run_id="run-x", status="drafted")

    def get_db():
        with psycopg.connect(URL) as connection:
            yield connection

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    pretend = Investigator(connect=lambda: psycopg.connect(URL), saver=lambda: postgres_saver(URL),
                           make_model=replies)
    app = create_app(get_db, WEB / "dist", shops=(shop,), investigator=pretend)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", lesson
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    errors = []
    tab = context.new_page()
    tab.set_default_timeout(10_000)
    tab.on("pageerror", lambda error: errors.append(str(error)))
    yield tab
    context.close()
    assert errors == []


def tab_to(page, name, limit=60):
    """Press Tab until the thing with this text has the keyboard."""
    for _ in range(limit):
        page.keyboard.press("Tab")
        if name in page.evaluate("document.activeElement.textContent || ''"):
            return
    raise AssertionError(f"The keyboard never reached {name!r}")


def sign_in(page, address, who):
    page.goto(address)
    page.get_by_role("button", name=who).wait_for()
    tab_to(page, who)
    page.keyboard.press("Enter")
    page.get_by_role("heading", name="Appeals").wait_for()


@pytest.mark.parametrize("path, heading", [
    ("", "Appeals"), ("#/appeals/D-104", "Appeal"), ("#/replay", "Replay"),
    ("#/impact", "Impact"), ("#/lessons", "Lesson"), ("#/reports", "Audit reports"),
    ("#/reports/H02", "Audit report"),
])
def test_no_page_scrolls_sideways_on_a_phone(page, site, path, heading):
    address, _ = site
    sign_in(page, address, "Support reviewer")
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(f"{address}/{path}")
    page.get_by_role("heading", name=heading).first.wait_for()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    if path == "#/appeals/D-104":
        expect(page.get_by_role("button", name="Go to your decision")).to_be_in_viewport()


def test_a_reviewer_approves_an_appeal_with_the_keyboard_only(page, site):
    address, _ = site
    sign_in(page, address, "Support reviewer")
    tab_to(page, "D-104")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Approve refund").wait_for()
    tab_to(page, "Approve refund")
    page.keyboard.press("Enter")
    dialog = page.get_by_role("alertdialog")
    expect(dialog.get_by_role("button", name="Yes, approve refund")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.get_by_role("button", name="Approve refund")).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+Tab")
    page.keyboard.type("The keyboard parcel was lost.")
    tab_to(page, "Yes, approve refund")
    page.keyboard.press("Enter")
    expect(page.get_by_text("No money has been sent.")).to_be_visible()


def test_a_lesson_owner_approves_a_lesson_with_the_keyboard_only(page, site):
    address, lesson = site
    sign_in(page, address, "Lesson owner")
    page.goto(f"{address}/#/lessons")
    page.get_by_text(lesson.lesson_id).wait_for()
    card = page.locator("[data-slot=card]", has_text=lesson.lesson_id)
    card.get_by_role("button", name="Approve lesson").focus()
    page.keyboard.press("Enter")
    tab_to(page, "Yes, approve it")
    page.keyboard.press("Enter")
    expect(card.get_by_text("Lesson owner,")).to_be_visible()


def test_a_reviewer_runs_an_investigation_with_the_keyboard_only(page, site):
    address, _ = site
    sign_in(page, address, "Support reviewer")
    page.goto(f"{address}/#/appeals/D-104")
    button = page.get_by_role("button", name="Run investigation")
    button.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("alertdialog")
    expect(dialog).to_contain_text("never more than 6")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.get_by_text("Gemini requests used")).to_have_count(0)
    page.keyboard.press("Enter")
    tab_to(page, "Yes, run it")
    page.keyboard.press("Enter")
    expect(page.get_by_text("A new draft lesson passed the checks.")).to_be_visible()
    expect(page.get_by_text("Gemini requests used: 3")).to_be_visible()


def test_the_original_records_can_be_read_in_full(page, site):
    address, _ = site
    sign_in(page, address, "Support reviewer")
    page.goto(f"{address}/#/appeals/D-104")
    button = page.get_by_role("button", name="Show the original records")
    for _ in range(2):  # the first time, and again after closing
        button.click()
        box = page.locator("[data-slot=accordion-content]")
        page.wait_for_timeout(600)  # let it finish opening
        assert box.evaluate("e => e.scrollHeight <= e.clientHeight && e.clientHeight > 40")
        button.click()
        page.wait_for_timeout(600)
