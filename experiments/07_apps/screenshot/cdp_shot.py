"""Render a `fastmcp dev apps` launch page in headless Chrome (DevTools protocol) and screenshot it.

Usually run through ``devshot.sh``, which starts the dev server, opens a session and creates the launch.

usage: uv run --with websockets python -I cdp_shot.py COOKIE_JAR PATH OUT.png [WAIT_S] [STEPS] [WAIT2_S]

- COOKIE_JAR: a curl cookie jar holding the dev UI's session cookie (from ``GET /?token=...``).
- PATH: the launch page path, e.g. ``/launch?id=...`` (from ``POST /api/launch``).
- STEPS: optional input after WAIT_S seconds, ``;``-separated: ``click:X,Y``, ``key:Enter``,
  ``wait:SECONDS``, ``shot:FILE.png``. Mouse events land on whatever is at X,Y, inside the app
  iframe too. Example: ``click:217,282;wait:1;click:163,344``.
- ``CHROME`` env var overrides the browser path.
"""

import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import websockets

CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
DEV_URL = "http://127.0.0.1:8080"
PORT = 9333
KEY_CODES = {"Enter": 13, "Escape": 27, "ArrowUp": 38, "ArrowDown": 40}


def cookie_from_jar(jar: str) -> tuple[str, str]:
    with open(jar, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 7 and parts[5].startswith("fastmcp"):
                return parts[5], parts[6]
    raise SystemExit("no fastmcp session cookie in the jar")


class Page:
    def __init__(self, ws) -> None:
        self.ws = ws
        self.next_id = 0
        self.console: list[str] = []
        self.shots: dict[str, bytes] = {}  # written to disk by main() after the session

    async def send(self, method: str, **params):
        self.next_id += 1
        my_id = self.next_id
        await self.ws.send(json.dumps({"id": my_id, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.console.append("EXC " + msg["params"]["exceptionDetails"].get("text", ""))
            if msg.get("id") == my_id:
                return msg.get("result", msg)

    async def idle(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            await self.send("Runtime.evaluate", expression="1")  # keeps events flowing
            await asyncio.sleep(0.5)

    async def screenshot(self, out: str) -> None:
        shot = await self.send("Page.captureScreenshot", format="png")
        self.shots[out] = base64.b64decode(shot["data"])

    async def run_steps(self, steps: str) -> None:
        for step in filter(None, steps.split(";")):
            kind, _, arg = step.partition(":")
            if kind == "click":
                x, y = (float(v) for v in arg.split(","))
                for ev in ("mousePressed", "mouseReleased"):
                    await self.send(
                        "Input.dispatchMouseEvent", type=ev, x=x, y=y, button="left", clickCount=1
                    )
            elif kind == "key":
                for ev in ("keyDown", "keyUp"):
                    await self.send(
                        "Input.dispatchKeyEvent",
                        type=ev,
                        key=arg,
                        windowsVirtualKeyCode=KEY_CODES.get(arg, 0),
                    )
            elif kind == "wait":
                await self.idle(float(arg))
            elif kind == "shot":
                await self.screenshot(arg)
            else:
                raise SystemExit(f"unknown step {step!r}")


def start_chrome() -> tuple[subprocess.Popen, str, str]:
    """Start headless Chrome; return the process, its page's DevTools URL and the profile dir."""
    profile = tempfile.mkdtemp(prefix="cdp-shot-")
    chrome = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={profile}",
            "--window-size=1400,1400",
            "--no-first-run",
            "--no-default-browser-check",
            "about:blank",
        ]
    )
    for _ in range(50):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json") as resp:
                targets = json.load(resp)
            target = next(t for t in targets if t["type"] == "page")
            return chrome, target["webSocketDebuggerUrl"], profile
        except (OSError, StopIteration):
            time.sleep(0.2)
    chrome.terminate()
    raise SystemExit("Chrome's DevTools endpoint did not come up")


async def capture(ws_url: str, cookie: tuple[str, str], path: str, out: str, wait: float,
                  steps: str, wait2: float) -> Page:  # fmt: skip
    async with websockets.connect(ws_url, max_size=50_000_000) as ws:
        page = Page(ws)
        await page.send("Runtime.enable")
        await page.send("Network.enable")
        await page.send("Network.setCookie", name=cookie[0], value=cookie[1], url=DEV_URL + "/")
        await page.send("Page.enable")
        await page.send("Page.navigate", url=DEV_URL + path)
        await page.idle(wait)
        if steps:
            await page.run_steps(steps)
            await page.idle(wait2)
        await page.screenshot(out)
        return page


def main() -> None:
    jar, path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    wait = float(sys.argv[4]) if len(sys.argv) > 4 else 10
    steps = sys.argv[5] if len(sys.argv) > 5 else ""
    wait2 = float(sys.argv[6]) if len(sys.argv) > 6 else 3
    cookie = cookie_from_jar(jar)
    chrome, ws_url, profile = start_chrome()
    try:
        page = asyncio.run(capture(ws_url, cookie, path, out, wait, steps, wait2))
    finally:
        chrome.terminate()
        chrome.wait(timeout=10)
        shutil.rmtree(profile, ignore_errors=True)
    for file, data in page.shots.items():
        with open(file, "wb") as f:
            f.write(data)
        print("saved", file)
    for line in page.console[-10:]:
        print("console:", line[:200])


if __name__ == "__main__":
    main()
