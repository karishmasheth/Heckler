"""Tool 4: remember.

Keeps your task, what you marked as work, what Claude already decided, and
today's spending. It all lives in data/, which never goes to GitHub. Pages are
kept as scrambled codes (hashes), so the file is not a list of what you visited.
"""
import datetime
import hashlib
import json
import os
import pathlib
import re
import threading

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
DEFAULTS = {"hide_window": False, "task": "", "task_day": "", "said_work": {}, "decided": {}, "safari_checked": ""}
MOST_KEPT = 3000
# One site, many moods: here an answer covers one page, never the whole site.
MIXED_SITES = {"youtube.com", "youtu.be"}


def today():
    return datetime.date.today().isoformat()


def write_safely(file, content):
    """Writes to a spare file first, so a crash can't leave half a file."""
    file.parent.mkdir(exist_ok=True)
    spare = file.with_suffix(".tmp")
    spare.write_text(json.dumps(content, indent=1), encoding="utf-8")
    os.replace(spare, file)


def tidy_title(title):
    """'(3) WhatsApp' and '(4) WhatsApp' are the same page."""
    return " ".join(re.sub(r"\(\d+\+?\)", " ", title).lower().split())


class Memory:
    def __init__(self, file=DATA / "memory.json"):
        self.file = file
        self.lock = threading.RLock()
        self.data = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
            for key, value in DEFAULTS.items():
                if isinstance(saved.get(key), type(value)):
                    self.data[key] = saved[key]
        except (OSError, ValueError, AttributeError):
            pass
        if self.data["task_day"] != today():    # yesterday's task would only mislead him
            self.data["task"] = ""

    def __getitem__(self, key):
        return self.data[key]

    def set(self, key, value):
        with self.lock:
            self.data[key] = value
            self.save()

    def save(self):
        with self.lock:
            for pile in ("said_work", "decided"):
                while len(self.data[pile]) > MOST_KEPT:
                    del self.data[pile][next(iter(self.data[pile]))]
            try:
                write_safely(self.file, self.data)
            except OSError:
                print("I couldn't save that, so I'll forget it when I quit.", flush=True)

    # ---- your task ----
    @property
    def task(self):
        return self.data["task"]

    def set_task(self, text):
        with self.lock:
            self.data["task"] = " ".join(text.split())[:200]
            self.data["task_day"] = today()
            self.save()

    # ---- answers ----
    def _code(self, place, title=None):
        words = "|".join([self.task.lower(), place, "*" if title is None else "=" + tidy_title(title)])
        return hashlib.sha256(words.encode()).hexdigest()[:24]

    def you_said_work(self, place, title):
        with self.lock:
            return self._code(place) in self.data["said_work"] or self._code(place, title) in self.data["said_work"]

    def remember_work(self, place, title):
        with self.lock:
            self.data["said_work"][self._code(place, title if place in MIXED_SITES else None)] = 1
            self.save()

    def decided(self, place, title):
        """'work', 'drift' or None, for the task you're on now."""
        with self.lock:
            return self.data["decided"].get(self._code(place, title)) or self.data["decided"].get(self._code(place))

    def remember_decision(self, task, place, title, answer, whole_site):
        with self.lock:
            if task != self.task:
                return                          # you changed task while Claude was thinking
            whole = whole_site and place not in MIXED_SITES
            self.data["decided"][self._code(place, None if whole else title)] = answer
            self.save()

    def forget_answers(self):
        with self.lock:
            self.data["said_work"], self.data["decided"] = {}, {}
            self.save()


class Purse:
    """Today's spending, in US dollars, and the most Brian may spend in a day."""

    # Set aside before each question. Far more than one costs, so the limit can't be overshot.
    SET_ASIDE = 0.0005

    def __init__(self, file=DATA / "spending.json"):
        self.file = file
        self.lock = threading.Lock()

    def _read(self):
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            spent = float(saved["spent"])
            if spent != spent or spent < 0:
                raise ValueError
            return spent if saved["day"] == today() else 0.0
        except FileNotFoundError:
            return 0.0
        except (OSError, ValueError, KeyError, TypeError):
            # Unreadable: assume it's all gone for today, rather than spend blindly.
            try:
                touched = datetime.date.fromtimestamp(self.file.stat().st_mtime).isoformat()
            except OSError:
                touched = today()
            return float("inf") if touched == today() else 0.0

    def spent(self):
        with self.lock:
            return self._read()

    def set_aside(self, limit):
        """True if there's room for one more question. Saved before the question is sent."""
        with self.lock:
            spent = self._read()
            if spent + self.SET_ASIDE > limit:
                return False
            try:
                write_safely(self.file, {"day": today(), "spent": spent + self.SET_ASIDE})
            except OSError:
                return False                    # can't keep count, so don't spend
            return True

    def settle(self, cost):
        """Swaps the amount set aside for what it really cost."""
        with self.lock:
            spent = self._read()
            if spent == float("inf"):
                return
            try:
                write_safely(self.file, {"day": today(), "spent": max(0.0, spent - self.SET_ASIDE) + cost})
            except OSError:
                pass
