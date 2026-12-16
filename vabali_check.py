"""
Checks Vabali's booking page ONCE and sends a phone alert (via ntfy) if the
chosen part of the day is open. GitHub runs this on a schedule.
Settings come from GitHub (secrets and the workflow file), not from this file.
"""
import os
import sys
import urllib.request
from playwright.sync_api import sync_playwright

BOOKING_URL = os.environ["BOOKING_URL"]
NTFY_TOPIC = os.environ["NTFY_TOPIC"]
PEOPLE = int(os.environ.get("PEOPLE", "2"))
WATCH_PERIOD = os.environ.get("WATCH_PERIOD", "morning")

PERIODS = {"morning": "Morning", "midday": "Mid-day", "evening": "Evening"}


def notify(message: str) -> None:
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": "Vabali slot available!", "Priority": "high"},
    )
    urllib.request.urlopen(req, timeout=15)


def check(page) -> dict:
    page.goto(BOOKING_URL, wait_until="networkidle", timeout=60_000)
    page.wait_for_selector("#ticketing-time-morning", state="attached", timeout=30_000)
    try:
        page.get_by_role("button", name="Ablehnen").click(timeout=3000)
    except Exception:
        pass
    plus = page.locator("button.spkl-plus").first
    for _ in range(PEOPLE - 1):
        plus.click()
        page.wait_for_timeout(800)
    page.wait_for_timeout(1500)
    people_shown = page.locator("span.spkl-mengenzaehler").first.inner_text().strip()
    status = {k: page.locator(f"#ticketing-time-{k}").is_enabled() for k in PERIODS}
    status["_people"] = people_shown
    return status


def main() -> None:
    last_error = None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for attempt in range(3):  # retry a couple of times on network hiccups
            try:
                page = browser.new_page(viewport={"width": 1300, "height": 1600})
                s = check(page)
                summary = ", ".join(
                    f"{PERIODS[k]}: {'OPEN' if s[k] else 'full'}" for k in PERIODS
                )
                print(f"For {s['_people']} person(s) -> {summary}")
                if s[WATCH_PERIOD]:
                    notify(
                        f"{PERIODS[WATCH_PERIOD]} is now available for {s['_people']} "
                        f"on your date. Book now!"
                    )
                    print("Alert sent.")
                return
            except Exception as e:
                last_error = e
                print(f"Attempt {attempt + 1} failed: {e}")
    print("All attempts failed.")
    sys.exit(1)


if __name__ == "__main__":
    main()
