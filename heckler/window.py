"""Puts Brian on the Mac screen, with his small window and menu."""
import dataclasses
import os
import signal
import threading
import time
import traceback

import objc
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory,
    NSApplicationDidChangeScreenParametersNotification, NSBackingStoreBuffered,
    NSBezierPath, NSButton, NSColor, NSFont, NSMenu, NSMenuItem, NSPanel,
    NSRectFillUsingOperation, NSRunningApplication, NSScreen, NSStatusBar, NSTextField, NSView, NSWindow,
    NSWorkspace, NSCompositingOperationClear, NSVariableStatusItemLength,
    NSFloatingWindowLevel, NSStatusWindowLevel, NSLineCapStyleRound, NSLineJoinStyleRound,
    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowCollectionBehaviorIgnoresCycle, NSWindowCollectionBehaviorStationary,
    NSWindowStyleMaskBorderless, NSWindowStyleMaskClosable,
    NSWindowStyleMaskNonactivatingPanel, NSWindowStyleMaskTitled,
)
from Foundation import (
    NSActivityUserInitiatedAllowingIdleSystemSleep, NSMakeRect, NSNotificationCenter, NSObject, NSProcessInfo, NSTimer,
)
from PyObjCTools import AppHelper
from Quartz import (
    CGWindowListCopyWindowInfo, kCGNullWindowID, kCGWindowAlpha, kCGWindowBounds, kCGWindowLayer,
    kCGWindowListExcludeDesktopElements, kCGWindowListOptionOnScreenOnly, kCGWindowNumber,
    kCGWindowOwnerName, kCGWindowOwnerPID,
)

from . import drawing, look, memory, moods, sites, think, watcher

SCALE = 0.68    # Brian's size on screen
LOOK_EVERY = 1.0            # seconds
TOO_OLD = 6.0               # a sighting older than this is not trusted
PREVIEW_SECONDS = 8
HIDE_TITLE = "Hide him until I drift"
BREAK_MINUTES = 10
FAULTS = memory.DATA / "last-look.txt"
ANSWERS = {sites.WORK: "that's fine", sites.DRIFT: "distraction!",
           sites.UNSURE: "not sure, leaving you alone", sites.IGNORE: "not looking"}


class GhostPanel(NSPanel):
    """A window that can never take your clicks or your typing."""

    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class BrianView(NSView):
    brian = None
    on_error = None

    def isFlipped(self):
        return True

    def isOpaque(self):
        return False

    def hitTest_(self, point):
        return None

    def drawRect_(self, rect):
        try:
            NSColor.clearColor().set()
            NSRectFillUsingOperation(self.bounds(), NSCompositingOperationClear)
            for shape in drawing.draw(self.brian):
                paint(*shape)
        except Exception:
            self.on_error()


def paint(cmds, fill, stroke, width):
    path = NSBezierPath.bezierPath()
    for c in cmds:
        p = [v * SCALE for v in c[1:]]
        if c[0] == "M":
            path.moveToPoint_((p[0], p[1]))
        elif c[0] == "L":
            path.lineToPoint_((p[0], p[1]))
        elif c[0] == "C":
            path.curveToPoint_controlPoint1_controlPoint2_((p[4], p[5]), (p[0], p[1]), (p[2], p[3]))
        else:
            path.closePath()
    if fill is not None:
        NSColor.colorWithSRGBRed_green_blue_alpha_(*fill).set()
        path.fill()
    if stroke is not None:
        NSColor.colorWithSRGBRed_green_blue_alpha_(*stroke).set()
        path.setLineWidth_(width * SCALE)
        path.setLineCapStyle_(NSLineCapStyleRound)
        path.setLineJoinStyle_(NSLineJoinStyleRound)
        path.stroke()


def windows_on_screen():
    """Ordinary windows, front to back. Only position, size and app name: no titles, no pictures."""
    found = []
    options = kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements
    for info in CGWindowListCopyWindowInfo(options, kCGNullWindowID) or []:
        if info.get(kCGWindowLayer, 1) != 0 or info.get(kCGWindowAlpha, 1) < 0.5:
            continue
        pid, b = int(info[kCGWindowOwnerPID]), info[kCGWindowBounds]
        if pid == os.getpid() or b["Width"] < 60 or b["Height"] < 60:
            continue
        found.append(look.Window(int(info[kCGWindowNumber]), pid, str(info.get(kCGWindowOwnerName, "")),
                                 (b["X"], b["Y"], b["X"] + b["Width"], b["Y"] + b["Height"])))
    return found


def screen_boxes():
    """Each screen as left, top, right, bottom, counted from the top left like the windows are."""
    screens = NSScreen.screens()
    height = screens[0].frame().size.height if screens else 0
    boxes = []
    for s in screens:
        f = s.frame()
        top = height - f.origin.y - f.size.height
        boxes.append((f.origin.x, top, f.origin.x + f.size.width, top + f.size.height))
    return boxes


def make_ghost_panel():
    size = NSMakeRect(0, 0, drawing.WIDTH * SCALE, drawing.HEIGHT * SCALE)
    panel = GhostPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        size, NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
        NSBackingStoreBuffered, False)
    panel.setIgnoresMouseEvents_(True)      # clicks go straight through him
    panel.setOpaque_(False)
    panel.setBackgroundColor_(NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setLevel_(NSStatusWindowLevel)
    panel.setHidesOnDeactivate_(False)
    panel.setReleasedWhenClosed_(False)
    panel.setCollectionBehavior_(
        NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary
        | NSWindowCollectionBehaviorFullScreenAuxiliary | NSWindowCollectionBehaviorIgnoresCycle)
    return panel


class App(NSObject):

    def applicationDidFinishLaunching_(self, note):
        calm = bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
        self.brian = moods.Brian(calm=calm)
        self.watcher = watcher.Watcher()
        self.memory = memory.Memory()
        self.purse = memory.Purse()
        self.thinker = think.Thinker(self.memory, self.purse)
        self.safari = look.safari_version()
        self.hide_until_drift = False       # always starts unticked
        self.break_left = self.break_ends = 0.0
        self.paused = False
        self.sight = look.Sight(sites.UNSURE, "nothing yet")
        self.sight_age = 0.0
        self.since_look = LOOK_EVERY
        self.looking = False
        self.look_age = 0.0
        self.preview_left = 0.0
        self.last_note = None
        self.told = None
        self.wants_window = False
        signal.signal(signal.SIGUSR1, self.asked_for_window)
        self.shown = 1.0
        self.panel = make_ghost_panel()
        self.view = BrianView.alloc().initWithFrame_(self.panel.contentView().bounds())
        self.view.brian = self.brian
        self.view.on_error = self.give_up
        self.panel.setContentView_(self.view)
        self.place_brian()
        self.panel.setAlphaValue_(self.shown)
        self.panel.orderFrontRegardless()
        self.build_menu()
        self.build_buttons()
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self, "screensChanged:", NSApplicationDidChangeScreenParametersNotification, None)
        # Without this, the Mac may slow Brian's clock down while he's hidden.
        self.stay_on_time = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            NSActivityUserInitiatedAllowingIdleSystemSleep, "Brian is watching the clock")
        self.last = NSProcessInfo.processInfo().systemUptime()
        self.next_frame()
        print("Brian is awake. To stop him, click Quit in his window, or the brain at the top of your screen.", flush=True)
        if self.memory["hide_window"]:
            print("His window is hidden. To get it back, click the brain at the top of your screen,", flush=True)
            print("or open a new Terminal window and run the start command again.", flush=True)

    # ---- the clock ----
    @objc.python_method
    def next_frame(self):
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.25 if self.shown == 0 else 1 / self.brian.frames_per_second, self, "frame:", None, False)

    def frame_(self, timer):
        try:
            now = NSProcessInfo.processInfo().systemUptime()
            gap, self.last = now - self.last, now
            if self.wants_window:
                self.wants_window = False
                self.showButtons_(None)
            self.watch(gap)
            self.brian.tick(gap)
            self.fade(gap)
            if self.shown > 0:
                self.view.setNeedsDisplay_(True)
            self.next_frame()
        except Exception:
            self.give_up()

    # ---- watching ----
    @objc.python_method
    def watch(self, gap):
        if self.resting(gap):
            if self.preview_left > 0:
                self.preview_left -= gap
            elif self.brian.mood != moods.ASLEEP:
                self.brian.set_mood(moods.ASLEEP)
            return
        self.since_look += gap
        self.sight_age += gap
        self.look_age += gap
        if self.since_look >= LOOK_EVERY:
            self.since_look = 0.0
            self.look()
        answer = self.sight.answer if self.sight_age < TOO_OLD else sites.UNSURE
        mood = self.watcher.tick(answer, gap)
        if self.preview_left > 0:           # you pressed a mood button
            self.preview_left -= gap
        elif self.brian.mood != mood:
            self.brian.set_mood(mood)

    @objc.python_method
    def resting(self, gap):
        """On a break or paused, he doesn't look at anything at all."""
        if self.break_left > 0:
            # The real clock, so a break still ends on time if the Mac sleeps.
            self.break_left = max(0.0, self.break_ends - time.time())
            if self.break_left == 0:
                self.show_rest()
            else:
                minutes = int(self.break_left // 60) + 1
                self.tell(f"On a break. About {minutes} minute{'s' if minutes > 1 else ''} left. Not looking at anything.")
        elif self.paused:
            self.tell("Paused. Not looking at anything.")
        return self.break_left > 0 or self.paused

    @objc.python_method
    def recall(self, sight):
        """Your word comes first, then the plain rules, then what Claude already decided."""
        if not sight.place or sight.answer in (sites.IGNORE, sites.WORK):
            return sight
        if self.memory.you_said_work(sight.place, sight.title):
            return dataclasses.replace(sight, answer=sites.WORK, can_ask=False, why="you said it's work")
        if sight.can_ask:
            decided = self.memory.decided(sight.place, sight.title)
            if decided:
                why = "Claude thinks it's fine" if decided == sites.WORK else "Claude thinks it's a distraction!"
                return dataclasses.replace(sight, answer=decided, can_ask=False, why=why)
        return sight

    @objc.python_method
    def safari_proved(self):
        if self.memory["safari_checked"] != self.safari:
            self.memory.set("safari_checked", self.safari)

    @objc.python_method
    def look(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return
        if self.looking:
            return                          # still waiting for the last answer
        self.looking, self.look_age = True, 0.0
        browser_pids = {}
        for bundle in look.BROWSERS:
            for running in NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle):
                browser_pids[running.processIdentifier()] = bundle
        windows = windows_on_screen()
        pid, name = app.processIdentifier(), str(app.localizedName() or "")
        if pid == os.getpid() and windows:  # you're in Brian's own window, so judge the one behind it
            pid, name = windows[0].pid, windows[0].app
        facts = (pid, name, windows, screen_boxes(), browser_pids)
        # Worked out on the side, so a slow browser never freezes Brian.
        threading.Thread(target=self.look_properly, args=facts, daemon=True).start()

    @objc.python_method
    def look_properly(self, *facts):
        note = []
        try:
            sight, question = look.whole_picture(
                *facts, note=note, recall=self.recall, safari_proved=self.safari_proved,
                safari_checked=self.memory["safari_checked"] == self.safari or not think.settings()[0])
            if question:
                words = self.thinker.consider(question.place, question.title)
                if sight.answer == sites.UNSURE:
                    sight = dataclasses.replace(sight, why=words)
        except Exception:
            traceback.print_exc()
            note.append(traceback.format_exc())
            sight = look.Sight(sites.UNSURE, "something I can't read")
        self.write_note("\n".join([f"answer: {sight.answer}", *note]))
        AppHelper.callAfter(self.saw, sight)

    @objc.python_method
    def write_note(self, text):
        """Only the latest look, only counts and sizes. Lets Claude see why a look went wrong."""
        if text != self.last_note:
            self.last_note = text
            try:
                FAULTS.write_text(text + "\n", encoding="utf-8")
            except OSError:
                pass

    @objc.python_method
    def saw(self, sight):
        self.looking = False
        if self.paused or self.break_left > 0:
            return
        if self.look_age > TOO_OLD:         # a slow answer is about something you may have left
            return
        self.sight, self.sight_age = sight, 0.0
        self.tell(f"I see: {sight.name} ({sight.why or ANSWERS[sight.answer]})")
        key, limit = think.settings()
        spent = self.purse.spent()
        self.money_label.setStringValue_(
            "" if not key else "Claude today: limit reached" if spent > limit else f"Claude today: ${spent:.4f} of ${limit:.2f}")

    @objc.python_method
    def tell(self, text):
        if text != self.told:
            self.told = text
            self.status_label.setStringValue_(text)
            self.status_item.setTitle_(text if len(text) < 70 else text[:67] + "...")

    @objc.python_method
    def fade(self, gap):
        hiding = self.hide_until_drift and self.brian.mood == moods.ASLEEP and self.preview_left <= 0
        gap = min(gap, 0.25)                # quick to arrive, slower to leave
        shown = max(0.0, self.shown - gap / 0.5) if hiding else min(1.0, self.shown + gap / 0.2)
        if shown != self.shown:
            self.shown = shown
            self.panel.setAlphaValue_(shown)

    @objc.python_method
    def give_up(self):
        """If anything breaks, Brian leaves. He never gets stuck on screen."""
        traceback.print_exc()
        print("Brian hit a problem and has left. If you ask for help, include the lines above.", flush=True)
        self.panel.orderOut_(None)
        AppHelper.callAfter(NSApplication.sharedApplication().terminate_, None)

    @objc.python_method
    def place_brian(self):
        # The first screen is the main one, with the menu bar. visibleFrame leaves out the Dock.
        area = NSScreen.screens()[0].visibleFrame()
        x = area.origin.x + area.size.width - drawing.WIDTH * SCALE
        self.panel.setFrameOrigin_((x, area.origin.y))

    def screensChanged_(self, note):
        if NSScreen.screens():
            self.place_brian()

    # ---- buttons and menu ----
    @objc.python_method
    def build_menu(self):
        self.status = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        self.status.button().setTitle_("🧠")
        menu = NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)

        def add(title, action):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, "")
            item.setTarget_(self)
            menu.addItem_(item)
            return item

        self.status_item = add("I see: nothing yet", None)
        self.status_item.setEnabled_(False)
        add("This is work", "workPressed:")
        self.break_item = add(f"Take a {BREAK_MINUTES} minute break", "breakPressed:")
        self.pause_item = add("Pause", "pausePressed:")
        self.hide_item = add(HIDE_TITLE, "hidePressed:")
        add("Show Brian's window", "showButtons:")
        add("Forget what's work and what isn't", "forgetPressed:")
        add("Quit Brian", "quit:")
        self.status.setMenu_(menu)

        # Never seen, but without it Cmd+C and Cmd+V don't work in the task box.
        bar, edit = NSMenu.alloc().init(), NSMenu.alloc().initWithTitle_("Edit")
        for title, action, key in (("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"),
                                   ("Select All", "selectAll:", "a")):
            edit.addItem_(NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key))
        for each in (NSMenu.alloc().init(), edit):
            holder = NSMenuItem.alloc().init()
            holder.setSubmenu_(each)
            bar.addItem_(holder)
        NSApplication.sharedApplication().setMainMenu_(bar)

    @objc.python_method
    def build_buttons(self):
        w, h, edge = 360, 494, 16
        half = (w - 2 * edge - 8) / 2
        self.buttons = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, w, h), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered, False)
        self.buttons.setTitle_("Brian")
        self.buttons.setReleasedWhenClosed_(False)
        self.buttons.setLevel_(NSFloatingWindowLevel)
        inside = self.buttons.contentView()

        def place(thing, x, top, width, height):
            thing.setFrame_(NSMakeRect(x, h - top - height, width, height))
            inside.addSubview_(thing)
            return thing

        def words(text, top, height=16, size=12, make=NSTextField.labelWithString_):
            label = make(text)
            label.setFont_(NSFont.systemFontOfSize_(size))
            return place(label, edge + 2, top, w - 2 * edge - 4, height)

        def button(title, action, top, x=edge, width=w - 2 * edge, tag=0):
            b = NSButton.buttonWithTitle_target_action_(title, self, action)
            b.setTag_(tag)
            return place(b, x, top, width, 30)

        right = edge + half + 8
        self.status_label = words("I see: nothing yet", 12, 48, make=NSTextField.wrappingLabelWithString_)
        button("This is work", "workPressed:", 62)

        words("What are you working on? You can leave this empty.", 102)
        self.task_box = place(NSTextField.textFieldWithString_(self.memory.task), edge, 122, w - 2 * edge - 78, 24)
        self.task_box.setPlaceholderString_("e.g. researching AI agents")
        self.task_box.setTarget_(self)
        self.task_box.setAction_("taskEntered:")
        self.task_box.cell().setSendsActionOnEndEditing_(True)
        button("Save", "taskEntered:", 119, w - edge - 72, 72)
        self.task_note = words("", 150, size=11)
        self.show_task()

        self.break_button = button(f"Take a {BREAK_MINUTES} minute break", "breakPressed:", 176, edge, half)
        self.pause_button = button("Pause", "pausePressed:", 176, right, half)
        self.hide_box = place(NSButton.checkboxWithTitle_target_action_(HIDE_TITLE, self, "hidePressed:"),
                              edge + 2, 214, w - 2 * edge, 22)

        words("Try a mood:", 250)
        for i, mood in enumerate(moods.MOODS):
            button(moods.LABELS[mood], "moodPressed:", 270 + 34 * (i // 2), edge if i % 2 == 0 else right, half, i)
        button("Play them all", "playPressed:", 338, right, half)

        button("Hide this window", "hideWindowPressed:", 386, edge, half)
        button("Quit", "quit:", 386, right, half)
        self.money_label = words("", 430, size=11)
        words("Get this window back from the 🧠 at the top of your screen.", 452, size=11)

        self.buttons.setDelegate_(self)
        self.show_hide_choice()
        area = NSScreen.screens()[0].visibleFrame()
        self.buttons.setFrameTopLeftPoint_((area.origin.x + 60, area.origin.y + area.size.height - 60))
        if not self.memory["hide_window"]:
            self.showButtons_(None)

    @objc.python_method
    def show_task(self):
        self.task_note.setStringValue_(
            "Saved for today." if self.memory.task else "")

    def taskEntered_(self, sender):
        text = str(self.task_box.stringValue())
        if " ".join(text.split())[:200] != self.memory.task:
            self.memory.set_task(text)
        self.show_task()

    def workPressed_(self, sender):
        sight = self.sight
        if sight.answer == sites.IGNORE:
            self.tell("That page is private, so I'm not looking at it anyway.")
        elif not sight.place:
            self.tell("I can't tell what you're on, so there's nothing to remember.")
        else:
            self.memory.remember_work(sight.place, sight.title)
            self.tell("Got it, that's work. I'll remember for this task.")
            self.sight = dataclasses.replace(sight, answer=sites.WORK)

    def forgetPressed_(self, sender):
        self.memory.forget_answers()
        self.tell("Forgotten. I'll decide everything afresh.")

    # ---- rests ----
    def breakPressed_(self, sender):
        self.paused = False
        self.break_left = 0.0 if self.break_left > 0 else BREAK_MINUTES * 60.0
        self.break_ends = time.time() + self.break_left
        self.show_rest()

    def pausePressed_(self, sender):
        self.break_left = 0.0
        self.paused = not self.paused
        self.show_rest()

    @objc.python_method
    def show_rest(self):
        self.watcher = watcher.Watcher()        # a clean slate after any rest
        self.sight = look.Sight(sites.UNSURE, "nothing yet")
        self.since_look = LOOK_EVERY
        on_break = self.break_left > 0
        for thing in (self.break_button, self.break_item):
            thing.setTitle_("End the break" if on_break else f"Take a {BREAK_MINUTES} minute break")
        for thing in (self.pause_button, self.pause_item):
            thing.setTitle_("Carry on watching" if self.paused else "Pause")
        self.status.button().setTitle_("🧠☕" if on_break else "🧠⏸" if self.paused else "🧠")
        if not on_break and not self.paused:
            self.tell("I'm watching again.")

    # ---- hiding ----
    @objc.python_method
    def show_hide_choice(self):
        self.hide_box.setState_(1 if self.hide_until_drift else 0)
        self.hide_item.setState_(1 if self.hide_until_drift else 0)

    def hidePressed_(self, sender):
        self.hide_until_drift = not self.hide_until_drift
        self.show_hide_choice()

    def hideWindowPressed_(self, sender):
        self.buttons.orderOut_(None)
        self.memory.set("hide_window", True)

    def windowShouldClose_(self, sender):
        self.hideWindowPressed_(None)       # the red button does the same thing
        return False

    @objc.python_method
    def asked_for_window(self, *_):
        self.wants_window = True            # picked up on the next frame

    def showButtons_(self, sender):
        if self.memory["hide_window"]:
            self.memory.set("hide_window", False)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.buttons.makeKeyAndOrderFront_(None)

    def moodPressed_(self, sender):
        self.preview_left = PREVIEW_SECONDS
        self.brian.set_mood(moods.MOODS[sender.tag()])

    def playPressed_(self, sender):
        self.preview_left = sum(seconds for _, seconds in moods.STORY)
        self.brian.play_story()

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)


def run():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    delegate = App.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop(installInterrupt=True)
