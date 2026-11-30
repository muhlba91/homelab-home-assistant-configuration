"""Browser tests of the gate: Chrome driven by pytest-playwright over the Overview, themes, views and Tech Hub."""

import json
import os
import re
import time
from pathlib import Path

import pytest

from gate.common import BASE, CLIENT_ID, PLAN

SHOTS = os.environ.get("SHOTS")
BROKEN = re.compile(
    r"Custom element doesn.t exist|Configuration error|ButtonCardJSTemplateError",
    re.IGNORECASE,
)
# the registry catches a failing rule and only warns; a swallowed error would hide an alert
SWALLOWED = ("status rule failed", "status registry failed")
DASHBOARD = PLAN["url"].split("/")[1]

# the frontend probes integrations that a minimal config lacks and HA answers unknown_command;
# this is the only ignored rejection
INIT_SCRIPT = """
(() => {
  localStorage.setItem("hassTokens", JSON.stringify({ access_token: %(token)s, token_type: "Bearer", expires_in: 1e9, expires: Date.now() + 1e12, hassUrl: %(url)s, clientId: %(client)s, refresh_token: "" }));
  if (%(shots)s) localStorage.setItem("dockedSidebar", JSON.stringify("always_hidden"));
  window.addEventListener("unhandledrejection", (event) => {
    if (event.reason && event.reason.code === "unknown_command") event.preventDefault();
  });
})();
"""
DEEP_TEXT = """
() => {
  const out = [];
  const walk = (node) => {
    if (node.nodeType === 3) out.push(node.textContent);
    (node.shadowRoot ? [node.shadowRoot] : []).concat([...node.childNodes]).forEach(walk);
  };
  walk(document.body);
  return out.join(" ").replace(/\\s+/g, " ");
}
"""
RECT_OF = """
(query) => {
  const find = (root) => {
    const hit = root.querySelector(query);
    if (hit) return hit;
    for (const node of root.querySelectorAll("*")) {
      const inner = node.shadowRoot && find(node.shadowRoot);
      if (inner) return inner;
    }
    return null;
  };
  const element = find(document);
  if (!element) return null;
  const box = element.getBoundingClientRect();
  return { x: box.x + box.width / 2, y: box.y + box.height / 2, display: getComputedStyle(element).display };
}
"""
LINKS = """
() => {
  const found = [];
  const walk = (node) => {
    if (node.tagName === "A" && node.href) found.push(node.href);
    (node.shadowRoot ? [node.shadowRoot] : []).concat([...node.childNodes]).forEach(walk);
  };
  walk(document.body);
  return found;
}
"""
VARIABLES = """
(names) => names.map((name) => [name, getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()])
"""
SELECT_THEME = """
([theme, dark]) => localStorage.setItem("selectedTheme", JSON.stringify({ theme, dark }))
"""
PUBLISHED = """
() => ({
  ready: !!window.Origami && typeof window.Origami.createRegistry === "function",
  version: window.Origami && window.Origami.version,
  empty: window.Origami && window.Origami.config.empty,
  alarm: window.Origami && window.Origami.config.pill.alarm,
  title: window.Origami && window.Origami.config.words.alarm_title,
})
"""
LIVE_VERSION = """
(path) => document.querySelector("home-assistant").hass.callWS({ type: "lovelace/config", url_path: path, force: true }).then((config) => config.origami_version)
"""


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args: dict) -> dict:
    """Launch the installed Chrome: CHROME_PATH when set, else Playwright's chrome channel.

    browser_type_launch_args: the launch arguments of pytest-playwright
    """
    chrome = os.environ.get("CHROME_PATH")
    where = {"executable_path": chrome} if chrome else {"channel": "chrome"}
    return {**browser_type_launch_args, **where, "args": ["--no-sandbox", "--disable-gpu"]}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict) -> dict:
    """Open every page at the tablet size.

    browser_context_args: the context arguments of pytest-playwright
    """
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}}


class Browser:
    """One Chrome page: theme selection, text reading and screenshots."""

    def __init__(self, page):
        """Keep the page.

        page: the Playwright page
        """
        self.page = page

    def text(self) -> str:
        """Return the visible text of the page, shadow roots included."""
        return self.page.evaluate(DEEP_TEXT)

    def wait_for(self, pattern: str, seconds: float = 20) -> str:
        """Return the page text once it matches the pattern, or the last text after the wait.

        pattern: a regular expression searched in the text
        seconds: how long to wait
        """
        end = time.monotonic() + seconds
        text = ""
        while time.monotonic() < end:
            text = self.text()
            if re.search(pattern, text):
                return text
            time.sleep(0.3)
        return text

    def theme(self, theme: str, dark: bool) -> None:
        """Select a theme and a color mode in the Home Assistant frontend.

        theme: the theme name
        dark: true for dark mode
        """
        # a fresh page is about:blank, whose localStorage is not the instance's; the manifest is the cheapest page of it
        if not self.page.url.startswith(BASE):
            self.page.goto(f"{BASE}/manifest.json")
        self.page.evaluate(SELECT_THEME, [theme, dark])

    def open(self, path: str) -> None:
        """Open a path of the instance and wait until the network is idle.

        path: the path below the base URL
        """
        self.page.goto(f"{BASE}{path}", wait_until="networkidle", timeout=60000)

    def reload(self) -> None:
        """Reload the page and wait until the network is idle."""
        self.page.reload(wait_until="networkidle")

    def size(self, width: int, height: int) -> None:
        """Resize the viewport.

        width: the width in pixels
        height: the height in pixels
        """
        self.page.set_viewport_size({"width": width, "height": height})

    def shot(self, name: str, wait: float = 2.5) -> None:
        """Save a full-page screenshot when SHOTS is set.

        name: the file name without extension
        wait: seconds to wait for the page to settle
        """
        if not SHOTS:
            return
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        time.sleep(wait)
        self.page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)

    def rect(self, selector: str) -> dict | None:
        """Return the rectangle and display of the first match, or None without a match.

        selector: a CSS selector
        """
        return self.page.evaluate(RECT_OF, selector)


@pytest.fixture
def dash(page, token: str):
    """Yield the page of the test, signed in as the CI user; fail the test on a console error.

    page: the Playwright page of pytest-playwright
    token: the access token
    """
    script = INIT_SCRIPT % {
        "token": json.dumps(token),
        "url": json.dumps(BASE),
        "client": json.dumps(CLIENT_ID),
        "shots": "true" if SHOTS else "false",
    }
    page.context.add_init_script(script)
    errors: list[str] = []
    navigated = [0.0]
    page.on("pageerror", lambda error: errors.append(f"pageerror {str(error)[:200]}"))
    # leaving a page while the frontend still fetches one of its chunks logs a failed import;
    # that is the navigation, not the dashboard
    page.on("framenavigated", lambda _: navigated.__setitem__(0, time.monotonic()))

    def on_console(message) -> None:
        swallowed = message.type == "warning" and any(text in message.text for text in SWALLOWED)
        if message.type != "error" and not swallowed:
            return
        if message.location.get("url", "").endswith("/favicon.ico"):
            return
        if "Failed to fetch dynamically imported module" in message.text and time.monotonic() - navigated[0] < 3:
            return
        errors.append(f"console {message.text[:200]} {message.location.get('url', '')}")

    page.on("console", on_console)
    yield Browser(page)
    assert not errors, f"console errors ({len(errors)}): {' | '.join(errors)}"


def open_overview(dash: Browser) -> str:
    """Open the Overview and return its text once it has drawn.

    dash: the browser page
    """
    dash.open(PLAN["url"])
    return dash.wait_for(r"\S{3,}")


def test_overview_boot(dash: Browser) -> None:
    """The Overview loads every element, draws no error card and publishes the version the server reports.

    dash: the browser page
    """
    page = dash.page
    text = open_overview(dash)
    for part, element in PLAN["elements"].items():
        assert any(part in module for module in PLAN["modules"]), f"a module for {element} is in the generated list"
        assert page.evaluate("(name) => !!customElements.get(name)", element), f"custom element {element} is defined"
    assert not BROKEN.search(text), "no missing-element or configuration error card"
    assert not re.search(r"\b(unknown|unavailable)\b", text, re.IGNORECASE), "no unknown or unavailable when quiet"
    published = page.evaluate(PUBLISHED)
    assert published["ready"], "window.Origami publishes the registry"
    live = page.evaluate(LIVE_VERSION, DASHBOARD)
    assert published["version"], "window.Origami publishes the version"
    assert live == published["version"], "lovelace/config reports the embedded version"


def test_overview_alarm(dash: Browser, drive) -> None:
    """A triggered alarm changes the headline; then it is quiet again.

    dash: the browser page
    drive: sets a state and puts the plan state back after the test
    """
    page = dash.page
    open_overview(dash)
    published = page.evaluate(PUBLISHED)
    empty, title, alarm = published["empty"], published["title"], published["alarm"]
    assert empty in dash.wait_for(re.escape(empty), 15), f'quiet headline reads "{empty}"'
    drive(alarm, "triggered")
    assert title in dash.wait_for(re.escape(title), 15), f'triggered alarm shows "{title}"'

    drive(alarm, "disarmed")
    assert empty in dash.wait_for(re.escape(empty), 15), "headline is quiet again after the alarm"


def test_overview_content(dash: Browser) -> None:
    """The quiet Overview draws every room card, no NaN and the license link.

    dash: the browser page
    """
    page = dash.page
    open_overview(dash)
    quiet = dash.text()
    missing = [room["name"] for room in PLAN["rooms"] if room["name"] not in quiet]
    assert not missing, "every room card is drawn"
    assert "NaN" not in quiet, "no NaN on the page"
    # AGPL section 13: the source link is on the page for every viewer
    assert PLAN["source_url"] in page.evaluate(LINKS), "the source link is on the page"
    assert "AGPL-3.0" in dash.text(), "the license name is on the page"


@pytest.mark.parametrize("name", PLAN["themes"])
def test_theme(dash: Browser, name: str) -> None:
    """A theme resolves its variables in light and dark, and dark differs; with SHOTS set, the page theme is photographed.

    dash: the browser page
    name: the theme name
    """
    page = dash.page
    variables = PLAN["themes"][name]
    dash.open(PLAN["url"])
    light: list[str] = []
    for dark in (False, True):
        mode = "dark" if dark else "light"
        dash.theme(name, dark)
        dash.reload()
        resolved: list[list[str]] = []
        for _ in range(10):
            time.sleep(0.5)
            resolved = page.evaluate(VARIABLES, variables)
            if all(value for _, value in resolved):
                break
        empty = [key for key, value in resolved if not value]
        assert not empty, f"theme {name} {mode}: empty variables"
        if dark:
            assert any(value != light[i] for i, (_, value) in enumerate(resolved)), "dark values differ from light"
        else:
            light = [value for _, value in resolved]
        if SHOTS and name == PLAN["page_theme"]:
            for label, width, height in (("tablet", 1280, 800), ("phone", 390, 844)):
                dash.size(width, height)
                dash.reload()
                dash.shot(f"overview-{label}-{mode}", 1.5)
            dash.size(1280, 900)


def wait_for_plot(dash: Browser, seconds: float = 20) -> bool:
    """Wait until a Plotly graph is drawn on the page.

    dash: the browser page
    seconds: how long to wait
    """
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if dash.rect(".js-plotly-plot") is not None:
            return True
        time.sleep(0.5)
    return False


@pytest.mark.parametrize("room", PLAN["views"], ids=[room["id"] for room in PLAN["views"]])
def test_view(dash: Browser, room: dict) -> None:
    """A room view draws without errors, the first one with its graph; with SHOTS set, it is checked and photographed in three modes.

    dash: the browser page
    room: a room of the plan
    """
    modes = (
        (False, 1280, 800, "tablet-light"),
        (True, 1280, 800, "tablet-dark"),
        (False, 390, 844, "phone-light"),
    )
    for dark, width, height, suffix in modes if SHOTS else modes[:1]:
        dash.theme(PLAN["page_theme"], dark)
        dash.size(width, height)
        dash.open(f"/{DASHBOARD}/{room['id']}")
        text = dash.wait_for(re.escape(room["name"]))
        if suffix == "tablet-light":
            assert room["name"] in text, "the view draws its name"
            assert not BROKEN.search(text), "no missing-element or configuration error card"
            assert "NaN" not in text, "no NaN on the page"
            if room == PLAN["views"][0]:
                assert wait_for_plot(dash), "the first room view draws its graph"
        dash.shot(f"{room['id']}-{suffix}")


def test_tech_hub(dash: Browser) -> None:
    """The Tech Hub draws without errors; with SHOTS set, it is photographed in both modes.

    dash: the browser page
    """
    dash.size(1280, 800)
    dash.theme(PLAN["page_theme"], True)
    dash.open(PLAN["tech_url"])
    text = dash.wait_for("UPS")
    assert "UPS" in text, "the tech hub draws its system cards"
    assert not BROKEN.search(text), "no missing-element or configuration error card"
    assert "NaN" not in text, "no NaN on the page"
    dash.shot("tech-hub-tablet-dark")
    if SHOTS:
        dash.theme(PLAN["page_theme"], False)
        dash.reload()
        dash.shot("tech-hub-tablet-light")
