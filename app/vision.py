"""Lecture locale du tableau Odyssey, coordonnées sur une image de référence 16:9."""
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

SIZE = (2559, 1439)
MINERALS = {"or": "Gold", "gold": "Gold", "argent": "Silver", "silver": "Silver",
            "bertrandite": "Bertrandite", "gallite": "Gallite", "indite": "Indite"}
TARGET = 50_000_000
LIMIT = 20


def mineral(text):
    # Le canal rouge isole les champs blancs (quantité et marchandise).
    name = text.casefold().strip(" \t\r\n0123456789.,:;!")
    return MINERALS.get(name)


def amount(text):
    match = re.fullmatch(r"\s*(\d(?:[\s.,]?\d){0,7})\s*CR(?:\s*[I|])?\s*", text.upper())
    return int(re.sub(r"\D", "", match[1])) if match else None


def reference(suffix):
    path = next((Path(__file__).resolve().parents[1] / "screens").glob(f"*{suffix}.png"))
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def match(channel, template):
    scores = cv2.matchTemplate(channel, template, cv2.TM_CCOEFF_NORMED)
    return np.abs(scores)  # inversion orange/noir au survol


class Vision:
    def __init__(self):
        self.engine = OcrEngine.try_create_from_user_profile_languages()
        if not self.engine:
            raise RuntimeError("Install Windows text recognition for English or French.")
        self.icons = {}
        for state, suffix, x, y, w, h, color in [
            ("detail", 181839, 218, 335, 195, 205, 2),
            ("choix", 181017, 985, 738, 148, 146, 0),
            ("tableau", 181035, 170, 143, 87, 87, 0),
            ("services", 181007, 248, 613, 61, 60, 0),
            ("cockpit", 180954, 1200, 1040, 163, 53, 0),
        ]:
            icon = reference(suffix)[y:y+h, x:x+w, color].copy()
            self.icons[state] = (x, y, color, icon)
        self.rock = reference(181824)[837:909, 161:245, 0].copy()
        grid = reference(181035)
        # Tous, Combat, Transport, Freelance, Infiltration, Assistance.
        # Le volet des missions terminées fait passer Freelance à la ligne.
        self.layouts = (
            ((426, 607), (993, 607), (1560, 607), (2124, 607), (426, 875), (993, 875)),
            ((407, 607), (935, 607), (1462, 607), (407, 875), (935, 875), (1462, 875)),
        )
        self.tiles = [grid[y-70:y+70, x-80:x+80, 0].copy() for x, y in self.layouts[0]]

    def all_button(self, image):
        """Repère la grille avec deux icônes alignées, même sans le symbole ∞."""
        for layout in self.layouts:
            offsets = []
            for (x, y), icon in zip(layout, self.tiles):
                area = image[y-130:y+130, x-140:x+140, 0]
                _, score, _, (u, v) = cv2.minMaxLoc(match(area, icon))
                if score < .58:
                    continue
                for old_u, old_v in offsets:
                    if abs(old_u-u) <= 6 and abs(old_v-v) <= 6:
                        # Milieu de la bande de texte « Tous / All ».
                        left, top = layout[0]
                        return left + u - 60, top + v - 60 + 130
                offsets.append((u, v))
        return None

    def state(self, image):
        for state, (x, y, color, icon) in self.icons.items():
            if state == "tableau" and self.all_button(image) is not None:
                return "categories"
            h, w = icon.shape
            area = image[y-10:y+h+10, x-10:x+w+10, color]
            if np.ptp(area) < 70 or match(area, icon).max() < .61:
                continue
            if state == "tableau":
                # Trait orange à gauche du filtre « Tous les choix ».
                if (image[536:580, 1273:1290, 0] > 170).mean() > .12:
                    return "liste"
                return "inconnu"
            return state
        return "inconnu"

    def read(self, channel, scale=3):
        data = cv2.resize(channel, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        writer = DataWriter()
        writer.write_bytes(data.tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.GRAY8, data.shape[1], data.shape[0])
        return self.engine.recognize_async(bitmap).get().text

    def rows(self, image):
        red = image[:, :, 0]
        scores = match(red[590:1217, 150:255], self.rock).max(axis=1)
        for offset in np.where(scores > .54)[0]:
            if scores[offset] < scores[max(0, offset-30):offset+31].max():
                continue
            y = int(offset) + 590 + 34
            price = red[y:y+37, 257:433]
            if price.mean() < 130:
                price = 255 - price
            yield y, amount(self.read(price))

    def accepted(self, image):
        crop = 255 - image[379:416, 2300:2410, 0]
        for scale in (3, 4, 2):
            text = re.sub(r"\s", "", self.read(crop, scale))
            found = re.fullmatch(r"([0-9]|1[0-9]|20)/20", text)
            if found:
                return int(found[1])
        return None

    def can_accept(self, image):
        blue = image[1144:1210, 1780:2220, 2]
        if np.ptp(blue) < 100:
            return False
        crop = 255 - blue if blue.mean() < 130 else blue
        return " ".join(self.read(crop).upper().split()) in {
            "ACCEPTER MISSION", "ACCEPT MISSION"}

    def detail(self, image):
        red = image[:, :, 0]
        price = self.read(255 - red[980:1030, 540:820])
        cargo = self.read(255 - red[381:460, 520:1710], 2)
        return amount(price), mineral(cargo), cargo


def scrollbar(image):
    strip = image[590:1217, 1739:1749, 0]
    ys = np.where((strip > 95).sum(axis=1) >= 5)[0]
    if len(ys) < 4:
        return None
    return int(ys[0]), int(ys[-1])

