"""
Checks Vabali's booking page ONCE. If a watched part of the day (morning /
mid-day / evening) is open, it reads the exact time slots and sends a phone
alert (via ntfy) listing them. GitHub runs this on a schedule.
Settings come from GitHub (secrets and the workflow file), not from this file.
"""
import os
import sys
import urllib.request
from playwright.sync_api import sync_playwright

BOOKING_URL = os.environ["BOOKING_URL"]
NTFY_TOPIC = os.environ["NTFY_TOPIC"]
PEOPLE = int(os.environ.get("PEOPLE", "2"))

# Which parts of the day to alert on, comma-separated: morning, midday, evening
# ("midday" is Vabali's 1.00 pm - 6.00 pm slot, i.e. the afternoon)
WATCH_PERIODS = [
    x.strip() for x in os.environ.get("WATCH_PERIODS", "morning,midday").split(",") if x.strip()
]

# key: (display name, name Vabali uses inside the page for that slot list)
PERIODS = {
    "morning": ("Morning", "morgens"),
    "midday": ("Mid-day", "mittags"),
    "evening": ("Evening", "abends"),
}
WATCH_PERIODS = [k for k in WATCH_PERIODS if k in PERIODS]


def notify(message: str) -> None:
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": "Vabali slot available!", "Priority": "high"},
    )
    urllib.request.urlopen(req, timeout=15)


def check(page):
    page.goto(BOOKING_URL, wait_until="networkidle", timeout=60_000)
    # If these don't exist the page didn't load properly: never mistake that for "sold out"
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
    is_open = {k: page.locator(f"#ticketing-time-{k}").is_enabled() for k in PERIODS}

    # For each watched period that is open, click it and read the exact times.
    times = {}
    for k in WATCH_PERIODS:
        if not is_open[k]:
            continue
        try:
            page.locator(f"#ticketing-time-{k}-label").dispatch_event("click")
            page.wait_for_timeout(2500)
            container = PERIODS[k][1]
            times[k] = page.locator(
                f".spkl-time-{container}-container input[name='uhrzeit']"
            ).evaluate_all("els => els.map(e => e.value)")
        except Exception as e:
            print(f"Couldn't read times for {k}: {e}")
            times[k] = []
    return is_open, people_shown, times


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for attempt in range(3):  # retry a couple of times on network hiccups
            try:
                page = browser.new_page(viewport={"width": 1300, "height": 1600})
                is_open, people, times = check(page)
                summary = ", ".join(
                    f"{PERIODS[k][0]}: {'OPEN' if is_open[k] else 'full'}" for k in PERIODS
                )
                print(f"For {people} person(s) -> {summary}")
                for k, t in times.items():
                    print(f"  {PERIODS[k][0]} times: {', '.join(t) if t else '(none read)'}")

                parts = []
                for k in WATCH_PERIODS:
                    if is_open[k]:
                        t = times.get(k)
                        name = PERIODS[k][0]
                        parts.append(f"{name}: {', '.join(t)}" if t else f"{name}: open (check the site for times)")
                if parts:
                    notify(f"Slots for {people} on your date -> " + " | ".join(parts) + ". Book now!")
                    print("Alert sent.")
                return
            except Exception as e:
                print(f"Attempt {attempt + 1} failed: {e}")
    print("All attempts failed.")
    sys.exit(1)


if __name__ == "__main__":
    main()
