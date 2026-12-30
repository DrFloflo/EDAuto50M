"""Surveillance Elite Dangerous sous Windows. F8 pour arrêter."""
import ctypes as ct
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

INTERVAL = 610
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
    if stop_requested.is_set() or user.GetAsyncKeyState(0x77) & 0x8001:
        raise KeyboardInterrupt


def pause(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        check_stop()
        time.sleep(.05)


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
            raise RuntimeError("Elite Dangerous a perdu le premier plan.")
        rect, origin = wt.RECT(), wt.POINT()
        user.GetClientRect(self.hwnd, ct.byref(rect))
        user.ClientToScreen(self.hwnd, ct.byref(origin))
        if rect.bottom < 720 or abs(rect.right / rect.bottom - 16/9) > .015:
            raise RuntimeError("Fenêtre 16:9 requise.")
        return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom

    def guard(self):
        if self.bounds() != self.box:
            raise RuntimeError("Fenêtre déplacée ou redimensionnée.")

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
        raise RuntimeError(f"Écran attendu non reconnu ({', '.join(expected)}).")

    def move(self, x, y):
        self.guard()
        left, top, right, bottom = self.box
        user.SetCursorPos(left + round(x*(right-left)/SIZE[0]),
                          top + round(y*(bottom-top)/SIZE[1]))
        pause(.15)

    def click(self, state, x, y, *, confirm=None):
        self.move(x, y)
        current = self.capture()
        if self.vision.state(current) != state:
            raise RuntimeError("Écran modifié avant le clic.")
        if confirm is not None:
            confirm(current)
        self.guard()
        pt = wt.POINT()
        user.GetCursorPos(ct.byref(pt))
        l, t, r, b = self.box
        if abs(pt.x-l-x*(r-l)/SIZE[0]) > 5 or abs(pt.y-t-y*(b-t)/SIZE[1]) > 5:
            raise RuntimeError("La souris a bougé.")
        user.mouse_event(2, 0, 0, 0, 0)
        try:
            time.sleep(.075)
        finally:
            user.mouse_event(4, 0, 0, 0, 0)
        pause(.45)
        self.move(1830, 780)

    def scroll(self, direction):
        self.move(1050, 920)
        if self.vision.state(self.capture()) != "liste":
            raise RuntimeError("Liste perdue.")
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
                raise RuntimeError("Impossible de localiser la tuile Tous.")
            self.click("categories", *point)
            pause(.8)
            image = self.wait("liste", "categories")
            if self.vision.state(image) == "liste":
                return image
        raise RuntimeError("La grille reste affichée après deux clics sur Tous.")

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
            raise RuntimeError("Ouvre les services de spatioport pour commencer.")
        self.check_capacity(image)
        return self.rewind(image)

    def rewind(self, image):
        for _ in range(150):
            bar = scrollbar(image)
            if not bar or bar[0] <= 3:
                return image
            image = self.scroll(1)
        raise RuntimeError("Impossible de revenir en haut de liste.")

    def check_capacity(self, image):
        count = self.vision.accepted(image)
        if count == LIMIT:
            raise MissionsFull
        if count is None:
            raise RuntimeError("Compteur de missions illisible. Recherche arrêtée.")
        return count

    def accept(self, detail, name):
        before = self.check_capacity(detail)
        if not self.vision.can_accept(detail):
            raise RuntimeError("Bouton Accepter mission indisponible ou illisible.")

        def verify(current):
            if (self.check_capacity(current) != before
                    or self.vision.detail(current)[:2] != (TARGET, name)
                    or not self.vision.can_accept(current)):
                raise RuntimeError("Fiche modifiée. Acceptation annulée.")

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
        raise RuntimeError("Acceptation non confirmée par le compteur. Vérifie le jeu.")

    def scan(self, on_accept=None):
        image = self.open_board()
        last_rows = []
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
                log(f"Fiche minière · {reward} CR · lecture {raw!r}")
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
                    log("Fiche ignorée, montant illisible ou minerai non reconnu dans la sélection.")
                self.click("detail", 320, 1275)
                image = self.wait("liste")
                if scrollbar(image) != bar:
                    raise RuntimeError("Position de liste modifiée au retour de la fiche.")
            if refreshed:
                continue
            if not bar or bar[1] >= 622:
                self.click("liste", 320, 1275)
                self.wait("categories")
                self.click("categories", 320, 1275)
                self.wait("choix", "services")
                return None
            image = self.scroll(-1)
            new = scrollbar(image)
            if not new or new[0] <= bar[0]:
                raise RuntimeError("Défilement bloqué, recherche incomplète.")
            # Estime le déplacement du contenu d'après la hauteur du curseur.
            shift = (new[0]-bar[0])*627/(bar[1]-bar[0]+1)
            if shift > 545:
                raise RuntimeError("Défilement trop rapide, recherche incomplète.")
            last_rows = [(y-shift, price) for y, price in rows]
        raise RuntimeError("Limite de défilement atteinte.")


def run(report=lambda state, text, deadline=None: log(text)):
    vision = Vision()
    waiting = "Passe sur le jeu, aux services de spatioport ou au sélecteur de missions."
    report("En attente du jeu", waiting)
    while not (hwnd := game_window()):
        pause(.3)
    pause(2)
    while True:
        deadline = time.monotonic() + INTERVAL
        report("Recherche en cours", "Lecture du tableau des missions. Laisse la souris libre.", deadline)
        accepted = []

        def on_accept(name, count, image):
            accepted.append(name)
            report("Mission acceptée", f"{name} · 50 M CR · {count}/{LIMIT} missions acceptées.", deadline)
            folder = ROOT / "detections"
            folder.mkdir(exist_ok=True)
            Image.fromarray(image).save(folder / f"{datetime.now():%Y%m%d-%H%M%S}-{name}.png")

        try:
            Game(vision, hwnd).scan(on_accept)
        except MissionsFull:
            report("Limite atteinte", "20/20 missions acceptées. Surveillance arrêtée.")
            return
        message = ("Missions acceptées · " + ", ".join(accepted) if accepted
                   else "Aucune mission correspondante détectée.")
        report("Prochain passage", message, deadline)
        pause(max(0, deadline - time.monotonic()))
        if game_window() != hwnd:
            report("En attente du jeu", waiting)
        while game_window() != hwnd:
            pause(.5)


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        log("Arrêt demandé.")
    except RuntimeError as err:
        log(f"Arrêt · {err}")

