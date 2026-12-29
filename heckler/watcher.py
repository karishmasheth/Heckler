"""Turns what Brian sees into a mood, second by second."""
from . import moods, sites

# Seconds after he spots a distraction. He stares straight away.
ANGRY_AT = 6
WHIP_AT = 16
SMUG_FOR = 5
SMUG_AFTER = 3      # a slip shorter than this isn't worth gloating about


class Watcher:
    def __init__(self):
        self.mood = moods.ASLEEP
        self.drifting = 0.0
        self.smug_left = 0.0

    def tick(self, answer, seconds):
        # After the Mac sleeps, the gap must not count as drifting.
        seconds = max(0.0, min(seconds, 0.5))
        if answer == sites.DRIFT:
            self.smug_left = 0.0
            self.drifting += seconds
            if self.drifting >= WHIP_AT:
                self.mood = moods.WHIP
            elif self.drifting >= ANGRY_AT:
                self.mood = moods.ANGRY
            else:
                self.mood = moods.STARE
            return self.mood

        if answer == sites.WORK and self.drifting >= SMUG_AFTER:
            self.smug_left = SMUG_FOR           # you came back
        self.drifting = 0.0
        self.smug_left = max(0.0, self.smug_left - seconds)
        # Unsure or private: he simply leaves you alone.
        self.mood = moods.SMUG if self.smug_left > 0 else moods.ASLEEP
        return self.mood
