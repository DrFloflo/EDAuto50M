import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.main import Game, MissionsFull, run
from app import main
from app.vision import Vision, MINERALS, TARGET, reference, amount, mineral, scrollbar


def with_count(frame, count):
    image = Image.fromarray(frame)
    draw = ImageDraw.Draw(image)
    draw.rectangle((2300, 379, 2410, 416), "black")
    draw.text((2400, 397), f"{count}/20", font=ImageFont.truetype("arial.ttf", 20),
              fill="orange", anchor="rm")
    return np.asarray(image)


def sample(name, reward="50 000 000 CR"):
    image = Image.fromarray(reference(181839))
    draw = ImageDraw.Draw(image)
    draw.rectangle((526, 419, 730, 455), "black")
    draw.text((530, 417), name, font=ImageFont.truetype("arial.ttf", 27), fill="white")
    draw.rectangle((550, 984, 800, 1020), "black")
    draw.text((590, 985), reward, font=ImageFont.truetype("arial.ttf", 23), fill="white")
    return np.asarray(image)


class ScanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = Vision()

    def test_screens(self):
        for suffix, state in zip([180954, 181007, 181017, 181035, 181047, 181824, 181839],
                                 ["cockpit", "services", "choix", "categories", "liste", "liste", "detail"]):
            self.assertEqual(self.v.state(reference(suffix)), state)
        self.assertEqual(self.v.state(np.zeros((1439, 2559, 3), np.uint8)), "inconnu")
        self.assertEqual(scrollbar(reference(181047)), (0, 101))
        self.assertEqual(scrollbar(reference(181824)), (169, 252))
        self.assertEqual(list(self.v.rows(reference(181047))), [])
        rows = list(self.v.rows(reference(181824)))
        self.assertEqual(len(rows), 6)
        self.assertIn((969, 29754000), rows)
        self.assertEqual(self.v.detail(reference(181839))[:2], (29754000, None))

    def test_all_hover(self):
        grid = reference(181035).copy()
        grid[526:780, 150:702] = (255, 108, 0)
        grid = np.roll(grid, (28, -18), axis=(0, 1))
        self.assertEqual(self.v.state(grid), "categories")
        self.assertEqual(self.v.all_button(grid), (408, 765))
        self.assertIsNone(self.v.all_button(reference(181047)))

    @patch("app.main.pause")
    def test_completed_missions_layout(self, _):
        source = reference(181035)
        grid = source.copy()
        grid[526:1217, 150:2405] = 15
        # Reproduit les positions de la capture avec le volet bleu à droite.
        grid[533:868, 1770:2405] = (10, 36, 52)
        for x, y, nx, ny in [(426, 607, 407, 607), (993, 607, 935, 607),
                             (1560, 607, 1462, 607), (2124, 607, 407, 875),
                             (426, 875, 935, 875), (993, 875, 1462, 875)]:
            grid[ny-80:ny+170, nx-250:nx+250] = source[y-80:y+170, x-250:x+250]
        grid[527:777, 685:1185] = 40  # Combat indisponible
        self.assertEqual(self.v.state(grid), "categories")
        self.assertEqual(self.v.all_button(grid), (407, 737))
        hover = grid.copy()
        hover[527:777, 157:657] = (255, 108, 0)
        self.assertEqual(self.v.all_button(hover), (407, 737))
        game = Game.__new__(Game)
        game.vision = self.v
        rows = reference(181047)
        frames = iter([grid, rows])
        game.capture = lambda: next(frames)
        clicks = []
        game.click = lambda *args: clicks.append(args)
        self.assertIs(game.select_all(), rows)
        self.assertEqual(clicks, [("categories", 407, 737)])

    @patch("app.main.pause")
    def test_all_retry(self, _):
        game = Game.__new__(Game)
        game.vision = self.v
        grid, rows = reference(181035), reference(181047)
        frames = iter([grid, grid, grid, rows])
        game.capture = lambda: next(frames)
        clicks = []
        game.click = lambda *args: clicks.append(args)
        self.assertIs(game.select_all(), rows)
        self.assertEqual(clicks, [("categories", 426, 737)] * 2)

    def test_filter(self):
        for value in ("50 000 000 CR", "50,000,000 CR", "50000000 CR", "50.000.000 CR"):
            self.assertEqual(amount(value), TARGET)
        for value in ("5000000 CR", "50 000 001 CR", "150 000 000 CR", "50M", "50 000 000"):
            self.assertNotEqual(amount(value), TARGET)
        for value in ("Bromellite", "Gold ore", "Or et argent", "Palladium", "Indium", "Silverite"):
            self.assertIsNone(mineral(value))

    def test_ocr(self):
        for name, result in MINERALS.items():
            with self.subTest(name=name):
                self.assertEqual(self.v.detail(sample(name.title()))[:2], (TARGET, result))

    @patch("app.main.pause")
    def test_return_to_station(self, _):
        game = Game.__new__(Game)
        game.vision = self.v
        page = reference(181824).copy()
        page[590:1217, 1739:1749] = 0
        page[1134:1217, 1739:1749, 0] = 165
        screens = iter([reference(181035), reference(181035), reference(181047),
                        reference(181035), reference(181007)])
        game.capture = lambda: next(screens)
        clicks = []
        game.click = lambda state, x, y: clicks.append(state)
        # Défilement simulé par paliers jusqu'à la dernière page.
        def scroll(direction, steps):
            moves.append((direction, steps))
            return next(pages)
        def intermediate(offset):
            image = reference(181047).copy()
            image[590:1217, 1739:1749] = 0
            image[590+offset:673+offset, 1739:1749, 0] = 165
            return image
        moves = []
        pages = iter([intermediate(100), *[intermediate(n) for n in range(60, 544, 60)], page])
        game.scroll = scroll
        with patch.object(self.v, "rows", return_value=[(674, None), (773, 49999999),
                                                        (969, 29754000), (1068, 50000001)]):
            self.assertIsNone(game.scan())
        self.assertEqual(clicks, ["categories", "liste", "categories"])
        self.assertEqual(moves[:3], [(-1, 6), (1, 1), (-1, 5)])

    def test_selector_and_countdown(self):
        selector, grid, page = map(reference, (181017, 181035, 181047))
        page = page.copy()
        page[590:1217, 1739:1749] = 0
        frames = [selector, grid, grid, page, grid, selector]
        events = []
        def advance(seconds):
            if seconds > 10:
                clock.return_value += seconds

        def report(state, message, deadline=None):
            events.append((state, deadline))
            if state == "Scanning":
                clock.return_value += 25
            if len(events) == 5:
                raise KeyboardInterrupt

        with (patch("app.main.Vision", return_value=self.v),
              patch("app.main.game_window", return_value=1),
              patch("app.main.random.randint", side_effect=[480, 1500]) as interval,
              patch("app.main.user.GetAsyncKeyState", return_value=0),
              patch("app.main.time.monotonic", return_value=100) as clock,
              patch("app.main.pause", side_effect=advance) as pause,
              patch.object(Game, "bounds"),
              patch.object(Game, "capture", side_effect=frames * 2),
              patch.object(Game, "click") as click,
              self.assertRaises(KeyboardInterrupt)):
            run(report)
        self.assertEqual(events[1:], [("Scanning", 580), ("Next scan", 580),
                                      ("Scanning", 2080), ("Next scan", 2080)])
        interval.assert_called_with(480, 1500)
        pause.assert_any_call(455)
        self.assertEqual([c.args[0] for c in click.call_args_list],
                         ["choix", "categories", "liste", "categories"] * 2)

    def test_session_limit(self):
        events = []
        def finish(*args):
            clock.return_value = 21600
            main.check_stop()
        with (patch.object(main, "Vision"), patch.object(main, "game_window", return_value=1),
              patch.object(main.time, "monotonic", return_value=0) as clock,
              patch.object(main, "pause"), patch.object(main, "user") as user,
              patch.object(Game, "bounds"), patch.object(Game, "scan", side_effect=finish) as scan):
            user.GetAsyncKeyState.return_value = 0
            run(lambda *event: events.append(event))
            scan.assert_called_once()
        self.assertEqual(events[-1][0], "Session ended")
        self.assertEqual(main.session_end.get(), float("inf"))

    def test_last_countdown(self):
        events = []
        def advance(seconds):
            clock.return_value += 21500 if seconds == 2 else seconds
        with (patch.object(main, "Vision"), patch.object(main, "game_window", return_value=1),
              patch.object(main.time, "monotonic", return_value=0) as clock,
              patch.object(main, "pause", side_effect=advance), patch.object(main, "user") as user,
              patch.object(Game, "bounds"), patch.object(Game, "scan") as scan):
            user.GetAsyncKeyState.return_value = 0
            run(lambda *event: events.append(event))
            scan.assert_called_once()
        self.assertEqual(events[-2][0], "Session ends in")
        self.assertEqual(events[-2][2], 21600)
        self.assertEqual(events[-1][0], "Session ended")

    def test_mouse_path(self):
        game = Game.__new__(Game)
        game.box = (0, 0, 2559, 1439)
        paths = []
        for bend in (-.06, .06):
            with (patch.object(main, "user") as user, patch.object(game, "guard"),
                  patch.object(main, "pause"), patch.object(main.random, "uniform", side_effect=[.3, bend])):
                game.move(1998, 1179)
                path = [call.args for call in user.SetCursorPos.call_args_list]
                self.assertEqual(path[-1], (1998, 1179))
                self.assertTrue(all(0 <= x < 2559 and 0 <= y < 1439 for x, y in path))
                paths.append(path)
        self.assertNotEqual(*paths)

    @patch("app.main.pause")
    def test_navigation(self, _):
        game = Game.__new__(Game)
        game.vision = self.v
        screens = iter([reference(n) for n in (180954, 181007, 181017, 181035, 181035, 181047)])
        game.capture = lambda: next(screens)
        clicks = []
        game.click = lambda state, x, y: clicks.append(state)
        page = reference(181824).copy()
        page[590:1217, 1739:1749] = reference(181047)[590:1217, 1739:1749]
        page[590:1217, 1739:1749] = np.roll(page[590:1217, 1739:1749], 46, axis=0)
        im = Image.fromarray(page)
        draw = ImageDraw.Draw(im)
        draw.rectangle((257, 674, 433, 710), "black")
        draw.text((264, 678), "50 000 000 CR", font=ImageFont.truetype("arial.ttf", 21), fill="orange")
        detail = sample("Silver")
        after = with_count(reference(181047), 6).copy()
        after[590:1217, 1739:1749] = 0
        screens = iter([*screens, detail, after, reference(181035), reference(181017)])
        def click(state, x, y, confirm=None):
            if confirm:
                confirm(detail)
                self.assertEqual((x, y), (1998, 1179))
            clicks.append(state)
        game.click = click
        game.scroll = lambda direction, steps: np.asarray(im)
        accepted = []
        game.scan(lambda name, count, _: accepted.append((name, count)))
        self.assertEqual(accepted, [("Silver", 6)])
        self.assertEqual(clicks, ["cockpit", "services", "choix", "categories", "liste",
                                  "detail", "liste", "categories"])

    @patch("app.main.pause")
    def test_limit(self, _):
        game = Game.__new__(Game)
        game.vision = self.v
        game.capture = lambda: full
        full = with_count(reference(181035), 20)
        with patch.object(game, "click") as click, self.assertRaises(MissionsFull):
            game.scan()
        click.assert_not_called()
        frames = iter([with_count(sample("Gold"), 19), with_count(reference(181047), 20)])
        game.capture = lambda: next(frames)
        with (patch.object(game, "open_board", return_value=reference(181824)),
              patch.object(self.v, "rows", return_value=[(674, TARGET)]),
              patch.object(game, "click") as click, self.assertRaises(MissionsFull)):
            game.scan()
        self.assertEqual(click.call_count, 2)
        self.assertEqual(click.call_args.args, ("detail", 1998, 1179))

    @patch("app.main.pause")
    def test_accept_requires_confirmation(self, _):
        game = Game.__new__(Game)
        game.vision = self.v
        detail = sample("Gold")
        with patch.object(game, "click") as click, patch.object(game, "wait", return_value=reference(181047)):
            with self.assertRaises(RuntimeError):
                game.accept(detail, "Gold")
            click.assert_called_once()
            verify = click.call_args.kwargs["confirm"]
            with self.assertRaises(RuntimeError):
                verify(reference(181839))
            blocked = detail.copy()
            blocked[1144:1210, 1780:2220] = 0
            with self.assertRaises(RuntimeError):
                game.accept(blocked, "Gold")
            blocked[379:416, 2300:2410] = 0
            with self.assertRaises(RuntimeError):
                game.check_capacity(blocked)
            click.assert_called_once()


if __name__ == "__main__":
    unittest.main()
