"""Run with: python -m unittest discover tests   (needs no Mac and no packages)"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from heckler import drawing, moods


def run_for(brian, seconds, fps=24):
    for _ in range(int(seconds * fps)):
        brian.tick(1 / fps)
        yield brian


class Moods(unittest.TestCase):
    def test_every_mood_reaches_its_look(self):
        for mood in moods.MOODS:
            b = moods.Brian()
            b.set_mood(mood)
            list(run_for(b, 6))
            for key, target in moods.TARGETS[mood].items():
                self.assertAlmostEqual(b.now[key], target, delta=0.02, msg=f"{mood} {key}")

    def test_story_plays_in_order_and_ends_asleep(self):
        b = moods.Brian()
        b.play_story()
        seen = [b.mood]
        for _ in run_for(b, 26):
            if b.mood != seen[-1]:
                seen.append(b.mood)
        self.assertEqual(seen, ["asleep", "stare", "angry", "whip", "smug", "asleep"])

    def test_button_interrupts_story(self):
        b = moods.Brian()
        b.play_story()
        list(run_for(b, 4))
        b.set_mood("smug")
        list(run_for(b, 20))
        self.assertEqual(b.mood, "smug")

    def test_waking_the_mac_does_not_leap(self):
        b = moods.Brian("whip")
        b.tick(36000)
        self.assertLessEqual(b.time, 0.1)

    def test_unknown_mood_refused(self):
        with self.assertRaises(ValueError):
            moods.Brian().set_mood("dancing")


class Drawing(unittest.TestCase):
    def test_nothing_is_cut_off(self):
        for calm in (False, True):
            b = moods.Brian(calm=calm)
            b.play_story()
            for _ in run_for(b, 27):
                for cmds, _f, _s, width in drawing.draw(b):
                    for c in cmds:
                        for x, y in zip(c[1::2], c[2::2]):
                            self.assertTrue(width / 2 <= x <= drawing.WIDTH - width / 2, (b.mood, b.time, "x", x))
                            self.assertTrue(width / 2 <= y <= drawing.HEIGHT - width / 2, (b.mood, b.time, "y", y))

    def test_bubble_fits_and_points_at_him(self):
        for cmds, _f, _s, width in drawing.bubble():
            for c in cmds:
                for x, y in zip(c[1::2], c[2::2]):
                    self.assertTrue(0 <= x <= drawing.BUBBLE[0] and 0 <= y <= drawing.BUBBLE[1], (x, y))
        boxes = [drawing.QUESTION[2], drawing.ANSWERS[0][2], drawing.OR[2], drawing.ANSWERS[1][2]]
        for upper, lower in zip(boxes, boxes[1:]):
            self.assertLessEqual(upper[1] + upper[3], lower[1])      # nothing overlaps

    def test_colour_change_is_gradual(self):
        b = moods.Brian()
        b.play_story()
        last = b.now["red"]
        for _ in run_for(b, 27):
            self.assertLess(abs(b.now["red"] - last), 0.08)
            last = b.now["red"]


class Ghost(unittest.TestCase):
    """Reads the code, so nobody can quietly remove the click-through part."""

    def test_brian_cannot_take_clicks_or_typing(self):
        code = (ROOT / "heckler" / "window.py").read_text()
        self.assertIn("panel.setIgnoresMouseEvents_(True)", code)
        self.assertNotIn("setIgnoresMouseEvents_(False)", code)
        self.assertNotIn("addGlobalMonitor", code)
        self.assertNotIn("CGEventTap", code)
        self.assertNotIn("self.panel.makeKey", code)


if __name__ == "__main__":
    unittest.main()
