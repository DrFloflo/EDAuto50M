"""Surveillance Elite Dangerous sous Windows. F8 pour arrêter."""
import ctypes as ct
from contextvars import ContextVar
import random
from ctypes import wintypes as wt
from datetime import datetime
from pathlib import Path
import time
import sys
from threading import Event

import cv2
import numpy as np
from PIL import Image, ImageGrab
from .vision import LIMIT, SIZE, TARGET, Vision, scrollbar


class MissionsFull(Exception):
    """La limite de missions acceptées a été atteinte."""

class SessionExpired(Exception):
    pass


SESSION_SECONDS = 6 * 3600
MIN_INTERVAL = 8 * 60
MAX_INTERVAL = 25 * 60
session_end = ContextVar("session_end", default=float("inf"))
SCROLL_STEPS = 6
SCREEN_NAMES = {
    "services": "Starport Services",
    "choix": "the mission board selector",
    "categories": "the mission categories",
    "liste": "the mission list",
    "detail": "the mission details",
}
stop_requested = Event()
ROOT = Path(__file__).resolve().parents[1]
user = ct.windll.user32
kernel = ct.windll.kernel32
user.GetForegroundWindow.restype = wt.HWND
kernel.OpenProcess.restype = wt.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD)]
kernel.CloseHandle.argtypes = [wt.HANDLE]
user.SetProcessDPIAware()


def log(message):
    if sys.stdout is not None:
        print(time.strftime("[%H:%M:%S]"), message, flush=True)


def check_stop():
    if time.monotonic() >= session_end.get():
        raise SessionExpired
    if stop_requested.is_set() or user.GetAsyncKeyState(0x77) & 0x8001:
        raise KeyboardInterrupt


def pause(seconds):
    end = time.monotonic() + seconds
    while True:
        check_stop()
        remaining = end - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(.05, remaining))


def game_window():
    hwnd = user.GetForegroundWindow()
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid)
    if handle:
        try:
            path = ct.create_unicode_buffer(1024)
            if kernel.QueryFullProcessImageNameW(handle, 0, path, ct.byref(wt.DWORD(1024))):
                if Path(path.value).name.lower() in ("elitedangerous64.exe", "elitedangerous.exe"):
                    return hwnd
        finally:
            kernel.CloseHandle(handle)
    return None


class Game:
    def __init__(self, vision, hwnd):
        self.vision = vision
        self.hwnd = hwnd
        self.box = self.bounds()

    def bounds(self):
        check_stop()
        if not self.hwnd or game_window() != self.hwnd:
            raise RuntimeError("Elite Dangerous lost focus.")
        rect, origin = wt.RECT(), wt.POINT()
        user.GetClientRect(self.hwnd, ct.byref(rect))
        user.ClientToScreen(self.hwnd, ct.byref(origin))
        if rect.bottom < 720 or abs(rect.right / rect.bottom - 16/9) > .015:
            raise RuntimeError("Set the game window to a 16:9 aspect ratio.")
        return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom

    def guard(self):
        if self.bounds() != self.box:
            raise RuntimeError("The game window moved or changed size.")

    def capture(self):
        self.guard()
        image = ImageGrab.grab(bbox=self.box, all_screens=True)
        return cv2.resize(np.asarray(image), SIZE)

    def wait(self, *expected):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            image = self.capture()
            if self.vision.state(image) in expected:
                return image
            pause(.3)
        raise RuntimeError(f"Timed out waiting for {' or '.join(SCREEN_NAMES.get(s, s) for s in expected)}.")

    def move(self, x, y):
        self.guard()
        left, top, right, bottom = self.box
        pt = wt.POINT()
        if not user.GetCursorPos(ct.byref(pt)):
            raise RuntimeError("Could not read the cursor position.")
        start_x = min(max(pt.x, left), right - 1)
        start_y = min(max(pt.y, top), bottom - 1)
        dx = left + round(x*(right-left)/SIZE[0]) - start_x
        dy = top + round(y*(bottom-top)/SIZE[1]) - start_y
        duration = random.uniform(.18, .38)
        bend = random.uniform(-.06, .06)
        steps = round(duration * 60)
        for i in range(1, steps + 1):
            pause(duration / steps)
            self.guard()
            t = i / steps
            progress = t*t*(3 - 2*t)
            offset = bend * 4 * progress * (1 - progress)
            px = round(start_x + dx*progress - dy*offset)
            py = round(start_y + dy*progress + dx*offset)
            if not user.SetCursorPos(min(max(px, left), right-1), min(max(py, top), bottom-1)):
                raise RuntimeError("Could not move the cursor.")
        pause(.15)

    def click(self, state, x, y, *, confirm=None):
        self.move(x, y)
        current = self.capture()
        if self.vision.state(current) != state:
            raise RuntimeError("The screen changed before the click.")
        if confirm is not None:
            confirm(current)
        self.guard()
        pt = wt.POINT()
        user.GetCursorPos(ct.byref(pt))
        l, t, r, b = self.box
        if abs(pt.x-l-x*(r-l)/SIZE[0]) > 5 or abs(pt.y-t-y*(b-t)/SIZE[1]) > 5:
            raise RuntimeError("The mouse moved.")
        user.mouse_event(2, 0, 0, 0, 0)
        try:
            time.sleep(.075)
        finally:
            user.mouse_event(4, 0, 0, 0, 0)
        pause(.45)
        self.move(1830, 780)

    def scroll(self, direction, steps=SCROLL_STEPS):
        self.move(1050, 920)
        if self.vision.state(self.capture()) != "liste":
            raise RuntimeError("The mission list is no longer visible.")
        for i in range(steps):
            if i:
                pause(.04)
            self.guard()
            user.mouse_event(0x0800, 0, 0, 120 * direction, 0)
        pause(.55)
        self.move(1830, 780)
        return self.wait("liste")

    def select_all(self):
        # La grille apparaît parfois avant que le jeu n'accepte les clics.
        for delay in (.85, 2.0):
            pause(delay)
            image = self.wait("categories", "liste")
            if self.vision.state(image) == "liste":
                return image
            self.check_capacity(image)
            point = self.vision.all_button(image)
            if point is None:
                raise RuntimeError("Could not find the All tile.")
            self.click("categories", *point)
            pause(.8)
            image = self.wait("liste", "categories")
            if self.vision.state(image) == "liste":
                return image
        raise RuntimeError("The category grid is still visible after clicking All twice.")

    def open_board(self):
        state = self.vision.state(self.capture())
        if state == "cockpit":
            self.click("cockpit", 1280, 1128)
            self.wait("services")
            state = "services"
        if state == "services":
            self.click("services", 440, 703)
            state = self.vision.state(self.wait("choix", "categories"))
        if state == "choix":
            self.click("choix", 1055, 815)
            self.wait("categories")
            state = "categories"
        if state == "categories":
            image = self.select_all()
        elif state == "liste":
            image = self.wait("liste")
        else:
            raise RuntimeError("Open Starport Services to begin.")
        self.check_capacity(image)
        return self.rewind(image)

    def rewind(self, image):
        for _ in range(150):
            bar = scrollbar(image)
            if not bar or bar[0] <= 3:
                return image
            image = self.scroll(1)
        raise RuntimeError("Could not return to the top of the list.")

    def check_capacity(self, image):
        count = self.vision.accepted(image)
        if count == LIMIT:
            raise MissionsFull
        if count is None:
            raise RuntimeError("Could not read the mission count. Scan stopped.")
        return count

    def accept(self, detail, name):
        before = self.check_capacity(detail)
        if not self.vision.can_accept(detail):
            raise RuntimeError("The Accept Mission button is unavailable or unreadable.")

        def verify(current):
            if (self.check_capacity(current) != before
                    or self.vision.detail(current)[:2] != (TARGET, name)
                    or not self.vision.can_accept(current)):
                raise RuntimeError("Mission details changed. Acceptance canceled.")

        self.click("detail", 1998, 1179, confirm=verify)
        image = self.wait("liste")
        for _ in range(15):
            count = self.vision.accepted(image)
            if count == before + 1:
                return image, count
            if count == LIMIT:
                raise MissionsFull
            pause(.3)
            image = self.wait("liste")
        raise RuntimeError("The mission count did not confirm acceptance. Check your missions in the game.")

    def scan(self, on_accept=None):
        image = self.open_board()
        last_rows = []
        steps = SCROLL_STEPS
        for _ in range(150):
            bar = scrollbar(image)
            rows = list(self.vision.rows(image))
            refreshed = False
            for y, price in rows:
                if price != TARGET:
                    continue
                if any(abs(old_y-y) <= 5 and old_price == price for old_y, old_price in last_rows):
                    continue
                self.click("liste", 810, y)
                detail = self.wait("detail")
                reward, name, raw = self.vision.detail(detail)
                log(f"Mining mission · {reward} CR · OCR {raw!r}")
                if reward == TARGET and name:
                    image, count = self.accept(detail, name)
                    if on_accept:
                        on_accept(name, count, detail)
                    if count == LIMIT:
                        raise MissionsFull
                    # Les lignes changent de position après une acceptation.
                    image = self.rewind(image)
                    last_rows = []
                    refreshed = True
                    break
                if reward is None or (reward == TARGET and not name):
                    log("Skipped mission. Reward unreadable or mineral not on the list.")
                self.click("detail", 320, 1275)
                image = self.wait("liste")
                if scrollbar(image) != bar:
                    raise RuntimeError("The list position changed after closing the mission details.")
            if refreshed:
                continue
            if not bar or bar[1] >= 622:
                self.click("liste", 320, 1275)
                self.wait("categories")
                self.click("categories", 320, 1275)
                self.wait("choix", "services")
                return None
            image = self.scroll(-1, steps)
            while True:
                new = scrollbar(image)
                if not new or new[0] <= bar[0]:
                    raise RuntimeError("Scrolling stalled. Scan incomplete.")
                shift = (new[0]-bar[0])*627/(bar[1]-bar[0]+1)
                if shift <= 545:
                    break
                # Garde un chevauchement si six crans dépassent une page.
                if steps == 1:
                    raise RuntimeError("Scrolling was too fast. Scan incomplete.")
                steps -= 1
                image = self.scroll(1, 1)
            last_rows = [(y-shift, price) for y, price in rows]
        raise RuntimeError("Scroll limit reached.")


def run(report=lambda state, text, deadline=None: log(text)):
    token = session_end.set(time.monotonic() + SESSION_SECONDS)
    try:
        run_session(report)
    except SessionExpired:
        report("Session ended", "Six-hour limit reached. Monitoring stopped.")
    finally:
        session_end.reset(token)


def run_session(report):
    vision = Vision()
    waiting = "Switch to Elite Dangerous and open Starport Services or the mission board selector."
    report("Waiting for game", waiting)
    while not (hwnd := game_window()):
        pause(.3)
    pause(2)
    while True:
        check_stop()
        next_scan = time.monotonic() + random.randint(MIN_INTERVAL, MAX_INTERVAL)
        deadline = min(next_scan, session_end.get())
        report("Scanning", "Scanning the mission board. Keep the mouse still.", deadline)
        accepted = []

        def on_accept(name, count, image):
            accepted.append(name)
            report("Mission accepted", f"{name} · 50M CR · {count}/{LIMIT} missions accepted.", deadline)
            folder = ROOT / "detections"
            folder.mkdir(exist_ok=True)
            Image.fromarray(image).save(folder / f"{datetime.now():%Y%m%d-%H%M%S}-{name}.png")

        try:
            Game(vision, hwnd).scan(on_accept)
        except MissionsFull:
            report("Limit reached", "20/20 missions accepted. Monitoring stopped.")
            return
        message = ("Missions accepted · " + ", ".join(accepted) if accepted
                   else "No matching missions found.")
        if next_scan >= session_end.get():
            report("Session ends in", "No further scans scheduled for this session.", deadline)
            pause(max(0, deadline - time.monotonic()))
            raise SessionExpired
        report("Next scan", message, deadline)
        pause(max(0, deadline - time.monotonic()))
        if game_window() != hwnd:
            report("Waiting for game", waiting)
        while game_window() != hwnd:
            pause(.5)


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        log("Stop requested.")
    except RuntimeError as err:
        log(f"Stopped · {err}")

