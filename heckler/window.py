"""Puts Brian on the Mac screen, with his small window and menu."""
import dataclasses
import os
import signal
import threading
import time
import traceback

import objc
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSAttributedString, NSFontAttributeName,
    NSForegroundColorAttributeName, NSMutableParagraphStyle, NSParagraphStyleAttributeName,
    NSTextAlignmentCenter, NSTrackingActiveAlways, NSTrackingArea, NSTrackingInVisibleRect,
    NSTrackingMouseEnteredAndExited,
    NSApplicationDidChangeScreenParametersNotification, NSBackingStoreBuffered,
    NSBezierPath, NSButton, NSColor, NSFont, NSMenu, NSMenuItem, NSPanel,
    NSRectFillUsingOperation, NSRunningApplication, NSScreen, NSStatusBar, NSTextField, NSView,
    NSWorkspace, NSCompositingOperationClear, NSVariableStatusItemLength,
    NSFloatingWindowLevel, NSStatusWindowLevel, NSLineCapStyleRound, NSLineJoinStyleRound,
    NSWindowCollectionBehaviorCanJoinAllApplications, NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary, NSWindowOcclusionStateVisible,
    NSWorkspaceActiveSpaceDidChangeNotification,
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
BREAK_TITLE = f"{BREAK_MINUTES} minute break"
BREAK_WORDS = f"I'm taking a break for {BREAK_MINUTES} mins"
# On every desktop, and on top of apps that are full screen.
EVERYWHERE = (NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary
              | NSWindowCollectionBehaviorCanJoinAllApplications | NSWindowCollectionBehaviorIgnoresCycle)
FAULTS = memory.DATA / "last-look.txt"
ANSWERS = {sites.WORK: "that's fine", sites.DRIFT: "distraction!",
           sites.UNSURE: "not sure, leaving you alone", sites.IGNORE: "not looking"}


class GhostPanel(NSPanel):
    """A window that can never take your clicks or your typing."""

    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class OneClickButton(NSButton):
    """Works on the first click, even though you're busy in another app."""

    def acceptsFirstMouse_(self, event):
        return True


class AnswerButton(OneClickButton):
    """A comic button in Brian's bubble. It turns red under the mouse."""
    words, size, colour, under_mouse = "", 14, (1, 1, 1), False

    @objc.python_method
    def set_up(self, words, size, colour):
        self.words, self.size, self.colour = words, size, colour
        self.setBordered_(False)
        self.cell().setWraps_(True)
        self.setAttributedTitle_(comic_words(words, size, drawing.INK))
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), NSTrackingMouseEnteredAndExited | NSTrackingActiveAlways | NSTrackingInVisibleRect, self, None))

    def drawRect_(self, rect):
        size = self.bounds().size
        for shape in drawing.answer_button(size.width, size.height, drawing.RED if self.under_mouse else self.colour):
            paint(*shape, scale=1)
        # The words, nudged up to sit in the middle of the coloured face.
        title = self.attributedTitle()
        tall = title.size().height
        title.drawInRect_(NSMakeRect(4, (size.height - 4 - tall) / 2, size.width - 8, tall + 2))

    @objc.python_method
    def mouse_is(self, here):
        self.under_mouse = here
        self.setAttributedTitle_(comic_words(self.words, self.size, drawing.WHITE if here else drawing.INK))
        self.setNeedsDisplay_(True)

    def mouseEntered_(self, event):
        self.mouse_is(True)

    def mouseExited_(self, event):
        self.mouse_is(False)


def comic_words(text, size, colour):
    middle = NSMutableParagraphStyle.alloc().init()
    middle.setAlignment_(NSTextAlignmentCenter)
    return NSAttributedString.alloc().initWithString_attributes_(text, {
        NSFontAttributeName: comic_font(size), NSParagraphStyleAttributeName: middle,
        NSForegroundColorAttributeName: NSColor.colorWithSRGBRed_green_blue_alpha_(*colour)})


def comic_font(size):
    for name in ("ChalkboardSE-Bold", "ComicSansMS-Bold"):
        font = NSFont.fontWithName_size_(name, size)
        if font is not None:
            return font
    return NSFont.boldSystemFontOfSize_(size)


class BubbleView(NSView):
    def isFlipped(self):
        return True

    def isOpaque(self):
        return False

    def drawRect_(self, rect):
        for shape in drawing.bubble():
            paint(*shape, scale=1)
        for words, size, box in (drawing.QUESTION, drawing.OR):
            comic_words(words, size, drawing.INK).drawInRect_(NSMakeRect(*box))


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


def paint(cmds, fill, stroke, width, scale=SCALE):
    path = NSBezierPath.bezierPath()
    for c in cmds:
        p = [v * scale for v in c[1:]]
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
        path.setLineWidth_(width * scale)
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


def floating_panel(width, height, style):
    """A window with buttons that can sit over a full-screen app without pulling you out of it."""
    panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(0, 0, width, height), style | NSWindowStyleMaskNonactivatingPanel, NSBackingStoreBuffered, False)
    panel.setHidesOnDeactivate_(False)
    panel.setReleasedWhenClosed_(False)
    panel.setCollectionBehavior_(EVERYWHERE)
    return panel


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
    panel.setCollectionBehavior_(EVERYWHERE | NSWindowCollectionBehaviorStationary)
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
        self.last_button = "none"
        self.told = None
        self.wants_window = False
        signal.signal(signal.SIGUSR1, self.asked_for_window)
        self.shown = 1.0
        self.panel = make_ghost_panel()
        self.view = BrianView.alloc().initWithFrame_(self.panel.contentView().bounds())
        self.view.brian = self.brian
        self.view.on_error = self.give_up
        self.panel.setContentView_(self.view)
        self.build_helper()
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
        NSWorkspace.sharedWorkspace().notificationCenter().addObserver_selector_name_object_(
            self, "spaceChanged:", NSWorkspaceActiveSpaceDidChangeNotification, None)
        self.last = NSProcessInfo.processInfo().systemUptime()
        self.next_frame()
        print("Brian is awake. Fill in his box or leave it empty, then press Start working.", flush=True)
        print("For the box, his moods or to quit, click the brain at the top of your screen.", flush=True)
        print("Can't find the brain? Open a new Terminal window and run the start command again.", flush=True)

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
            self.show_helper()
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
        self.follow_you()
        self.where = (f"Brian: here {bool(self.panel.isOnActiveSpace())}, "
                      f"in view {bool(self.panel.occlusionState() & NSWindowOcclusionStateVisible)}, "
                      f"faded in {self.shown:.1f}, mood {self.brian.mood}; "
                      f"last button: {self.last_button}; "
                      f"his window: open {bool(self.buttons.isVisible())}, here {bool(self.buttons.isOnActiveSpace())}")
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
        self.write_note("\n".join([f"answer: {sight.answer}", self.where, *note]))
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
        self.helper.orderOut_(None)
        AppHelper.callAfter(NSApplication.sharedApplication().terminate_, None)

    @objc.python_method
    def place_brian(self):
        # The first screen is the main one, with the menu bar. visibleFrame leaves out the Dock.
        area = NSScreen.screens()[0].visibleFrame()
        x = area.origin.x + area.size.width - drawing.WIDTH * SCALE
        self.panel.setFrameOrigin_((x, area.origin.y))
        # Left of the jar at its biggest, so nothing overlaps.
        jar = x + (drawing.FEET[0] - 100 * moods.TARGETS[moods.WHIP]["size"]) * SCALE
        self.helper.setFrameOrigin_((jar - drawing.BUBBLE_TIP[0] - 2, area.origin.y + 20))

    def spaceChanged_(self, note):
        self.follow_you()

    @objc.python_method
    def follow_you(self):
        """If you've moved to a full-screen app and he got left behind, bring him along."""
        if self.helper_showing and not self.helper.isOnActiveSpace():
            self.helper.orderFrontRegardless()
        if self.panel.isOnActiveSpace():
            return
        self.panel.orderFrontRegardless()
        if not self.panel.isOnActiveSpace():
            old, self.panel = self.panel, make_ghost_panel()    # a new window opens where you are
            old.setContentView_(None)
            self.panel.setContentView_(self.view)
            self.panel.setAlphaValue_(self.shown)
            self.place_brian()
            self.panel.orderFrontRegardless()
            old.orderOut_(None)
            old.close()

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
        self.break_item = add(BREAK_WORDS, "breakPressed:")
        self.pause_item = add("Pause", "pausePressed:")
        self.hide_item = add(HIDE_TITLE, "hidePressed:")
        add("Open Brian's box", "showButtons:")
        faces = NSMenu.alloc().init()
        faces.setAutoenablesItems_(False)
        for i, mood in enumerate(moods.MOODS):
            face = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(moods.LABELS[mood], "moodPressed:", "")
            face.setTag_(i)
            face.setTarget_(self)
            faces.addItem_(face)
        everything = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Play them all", "playPressed:", "")
        everything.setTarget_(self)
        faces.addItem_(everything)
        add("Try a mood", None).setSubmenu_(faces)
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
        """His window. It opens when he starts. Close it and it stays away until you ask for it."""
        w, h, edge = 300, 296, 14
        half = (w - 2 * edge - 8) / 2
        self.buttons = floating_panel(w, h, NSWindowStyleMaskTitled | NSWindowStyleMaskClosable)
        self.buttons.setLevel_(NSFloatingWindowLevel)
        self.buttons.setBecomesKeyOnlyIfNeeded_(True)       # your typing stays put until you click the task box
        self.buttons.setTitle_("Brian")
        inside = self.buttons.contentView()

        def place(thing, x, top, width, height):
            thing.setFrame_(NSMakeRect(x, h - top - height, width, height))
            inside.addSubview_(thing)
            return thing

        def words(text, top, height=16, size=12, make=NSTextField.labelWithString_):
            label = make(text)
            label.setFont_(NSFont.systemFontOfSize_(size))
            return place(label, edge + 2, top, w - 2 * edge - 4, height)

        def button(title, action, top, x=edge, width=w - 2 * edge):
            return place(OneClickButton.buttonWithTitle_target_action_(title, self, action), x, top, width, 30)

        right = edge + half + 8
        self.status_label = words("I see: nothing yet", 10, 48, make=NSTextField.wrappingLabelWithString_)
        words("What are you working on? (optional)", 62)
        self.task_box = place(NSTextField.textFieldWithString_(self.memory.task), edge, 81, w - 2 * edge, 24)
        self.task_box.setPlaceholderString_("e.g. researching AI agents")
        self.task_box.setTarget_(self)
        self.task_box.setAction_("taskEntered:")
        self.task_box.cell().setSendsActionOnEndEditing_(True)
        self.task_note = words("", 108, size=11)
        self.show_task()

        self.break_button = button(BREAK_TITLE, "breakPressed:", 158, edge, half)
        self.pause_button = button("Pause", "pausePressed:", 158, right, half)
        self.hide_box = place(OneClickButton.checkboxWithTitle_target_action_(HIDE_TITLE, self, "hidePressed:"),
                              edge + 2, 130, w - 2 * edge, 22)
        self.close_button = button("Start working", "closePressed:", 198, edge, w - 2 * edge - 78)
        button("Quit", "quit:", 198, w - edge - 70, 70)
        words("This closes the box. To open it again, click the 🧠 at the top of your screen.", 234, 32, 11,
              NSTextField.wrappingLabelWithString_)
        self.money_label = words("", 272, size=11)

        self.buttons.setDelegate_(self)
        self.show_hide_choice()
        area = NSScreen.screens()[0].visibleFrame()
        self.buttons.setFrameTopLeftPoint_((area.origin.x + area.size.width - w - 20, area.origin.y + area.size.height - 20))
        self.showButtons_(None)

    @objc.python_method
    def build_helper(self):
        """A speech bubble with two answers. There only while he's cross with you."""
        w, h = drawing.BUBBLE
        self.helper = floating_panel(w, h, NSWindowStyleMaskBorderless)
        self.helper.setLevel_(NSStatusWindowLevel)
        self.helper.setOpaque_(False)
        self.helper.setBackgroundColor_(NSColor.clearColor())
        self.helper.setHasShadow_(False)
        inside = BubbleView.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
        self.helper.setContentView_(inside)
        for action, (words, size, box, colour) in zip(("workPressed:", "breakPressed:"), drawing.ANSWERS):
            answer = AnswerButton.buttonWithTitle_target_action_("", self, action)
            answer.setFrame_(NSMakeRect(*box))
            answer.set_up(words, size, colour)
            inside.addSubview_(answer)
        self.answers = list(inside.subviews())
        self.helper_showing = False

    @objc.python_method
    def show_helper(self):
        cross = (self.brian.mood in (moods.STARE, moods.ANGRY, moods.WHIP) and self.preview_left <= 0
                 and not self.paused and self.break_left <= 0)
        if cross != self.helper_showing:
            self.helper_showing = cross
            if cross:
                for answer in self.answers:     # forget where the mouse was last time
                    answer.mouse_is(False)
                self.helper.orderFrontRegardless()
            else:
                self.helper.orderOut_(None)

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
        self.last_button = "this is work"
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
        self.last_button = "break"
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
        self.break_button.setTitle_("End the break" if on_break else BREAK_TITLE)
        self.break_item.setTitle_("End the break" if on_break else BREAK_WORDS)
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

    def closePressed_(self, sender):
        self.taskEntered_(None)                 # saves the task even if you didn't press Enter
        self.buttons.orderOut_(None)
        self.close_button.setTitle_("Back to work")

    def windowShouldClose_(self, sender):
        self.closePressed_(None)            # the red button does the same thing
        return False

    @objc.python_method
    def asked_for_window(self, *_):
        self.wants_window = True            # picked up on the next frame

    def showButtons_(self, sender):
        self.buttons.orderFrontRegardless()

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
