"""Tool 3: change Brian's mood.

A mood is just a set of target numbers (how red, how big, how open his eyes
are). Brian slides towards the targets instead of jumping, which is also what
keeps him free of flashes.
"""
import math

ASLEEP, STARE, ANGRY, WHIP, SMUG = "asleep", "stare", "angry", "whip", "smug"
MOODS = (ASLEEP, STARE, ANGRY, WHIP, SMUG)

LABELS = {
    ASLEEP: "Half asleep",
    STARE: "One eye open",
    ANGRY: "Red and banging",
    WHIP: "Whip",
    SMUG: "Pleased with himself",
}

# eye_l / eye_r are screen left / screen right. 0 is shut, 1 is wide open.
TARGETS = {
    ASLEEP: dict(red=0.0, size=1.00, eye_l=0.28, eye_r=0.0, brow=0.0, bang=0.0, bubbles=0.10, whip=0.0, zzz=1.0, smug=0.0),
    STARE:  dict(red=0.0, size=1.00, eye_l=1.00, eye_r=0.0, brow=0.3, bang=0.0, bubbles=0.10, whip=0.0, zzz=0.0, smug=0.0),
    ANGRY:  dict(red=0.9, size=1.08, eye_l=0.85, eye_r=0.85, brow=1.0, bang=1.0, bubbles=1.00, whip=0.0, zzz=0.0, smug=0.0),
    WHIP:   dict(red=1.0, size=1.40, eye_l=0.95, eye_r=0.95, brow=1.0, bang=0.0, bubbles=1.00, whip=1.0, zzz=0.0, smug=0.0),
    SMUG:   dict(red=0.0, size=1.00, eye_l=0.45, eye_r=0.45, brow=-0.8, bang=0.0, bubbles=0.15, whip=0.0, zzz=0.0, smug=1.0),
}

# Roughly how many seconds each number takes to get most of the way there.
SPEED = dict(red=0.7, size=0.45, eye_l=0.12, eye_r=0.12, brow=0.18, bang=0.25,
             bubbles=0.6, whip=0.35, zzz=0.4, smug=0.25)

# The "play it all" button. (mood, seconds)
STORY = ((ASLEEP, 3.5), (STARE, 3.5), (ANGRY, 5.0), (WHIP, 7.0), (SMUG, 4.0), (ASLEEP, 0))


class Brian:
    """Holds the current mood and the numbers the drawing is made from."""

    def __init__(self, mood=ASLEEP, calm=False):
        self.mood = mood
        self.calm = calm          # True when the Mac's "Reduce motion" is on
        self.time = 0.0
        self.mood_time = 0.0
        self.now = dict(TARGETS[mood])
        self._story = None

    def set_mood(self, mood):
        if mood not in TARGETS:
            raise ValueError(f"Brian has no mood called {mood!r}")
        self._story = None
        self._switch(mood)

    def play_story(self):
        self._story = list(STORY)
        self._next_scene()

    def tick(self, seconds):
        # After the Mac sleeps the gap can be huge. Never leap forward.
        seconds = max(0.0, min(seconds, 0.1))
        self.time += seconds
        self.mood_time += seconds
        for key, target in TARGETS[self.mood].items():
            step = 1 - math.exp(-seconds / SPEED[key])
            self.now[key] += (target - self.now[key]) * step
        if self._story is not None and self.mood_time >= self._scene_ends:
            self._next_scene()

    @property
    def frames_per_second(self):
        return 8 if self.mood == ASLEEP and self.mood_time > 4 else 24

    def _switch(self, mood):
        if mood != self.mood:
            self.mood = mood
            self.mood_time = 0.0

    def _next_scene(self):
        if not self._story:
            self._story = None
            return
        mood, seconds = self._story.pop(0)
        self._switch(mood)
        self.mood_time = 0.0
        self._scene_ends = seconds
        if not self._story:
            self._story = None
