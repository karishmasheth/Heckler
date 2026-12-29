"""Tool 1: look.

Finds out which app is in front and which windows you can still see. If Chrome
or Safari has a window on show, asks it for the front tab's address and title in
each of its windows. It cannot see inside pages, what you type, or a picture of
your screen. Nothing it sees is written to disk or sent anywhere.
"""
import subprocess
from dataclasses import dataclass, field, replace

from . import sites

# A window counts as "still on screen" when at least this much of it is showing.
ENOUGH_SHOWING = 1 / 3
FIELD, ROW = "\x1f", "\x1e"

# "is running" is checked first, because otherwise asking a closed browser would open it.
# A private window's address is never even asked for.
CHROME = '''
set f to character id 31
set r to character id 30
set found to ""
if application id "com.google.Chrome" is running then
    tell application id "com.google.Chrome"
        repeat with n from 1 to (count of windows)
            try
                set w to window n
                set b to bounds of w
                set spot to ((id of w) as text) & f & (item 1 of b) & f & (item 2 of b) & f & (item 3 of b) & f & (item 4 of b)
                if (mode of w) is "incognito" then
                    set found to found & spot & f & "PRIVATE" & f & f & r
                else
                    set t to active tab of w
                    set found to found & spot & f & (URL of t) & f & (title of t) & f & r
                end if
            end try
        end repeat
    end tell
end if
return found
'''
# Safari has no official way to say a window is private, but it adds "Private" to the
# window's name. "PRIVATE!" means it was Safari's own label, not a word in the page title.
SAFARI = '''
set f to character id 31
set r to character id 30
set found to ""
if application id "com.apple.Safari" is running then
    tell application id "com.apple.Safari"
        repeat with n from 1 to (count of windows)
            try
                set w to window n
                set b to bounds of w
                set spot to ((id of w) as text) & f & (item 1 of b) & f & (item 2 of b) & f & (item 3 of b) & f & (item 4 of b)
                set t to current tab of w
                set windowName to name of w
                set tabName to name of t
                if tabName is missing value then set tabName to ""
                set inTitle to (tabName contains "Private")
                if (windowName contains "Private Browsing") or (windowName contains "Private" and not inTitle) then
                    set mark to "PRIVATE"
                    if not inTitle then set mark to "PRIVATE!"
                    set found to found & spot & f & mark & f & f & r
                else
                    set u to URL of t
                    if u is missing value then set u to ""
                    set found to found & spot & f & u & f & tabName & f & windowName & r
                end if
            end try
        end repeat
    end tell
end if
return found
'''
# The backup: just the front window. Used if the full question comes back empty.
CHROME_FRONT = '''
if application id "com.google.Chrome" is running then
    tell application id "com.google.Chrome"
        if (count of windows) is 0 then return ""
        if (mode of front window) is "incognito" then return "PRIVATE"
        set t to active tab of front window
        return (URL of t) & linefeed & (title of t)
    end tell
end if
return ""
'''
SAFARI_FRONT = '''
if application id "com.apple.Safari" is running then
    tell application id "com.apple.Safari"
        if (count of windows) is 0 then return ""
        if (name of front window) contains "Private Browsing" then return "PRIVATE"
        set t to current tab of front window
        set u to URL of t
        if u is missing value then return ""
        return u & linefeed & (name of t)
    end tell
end if
return ""
'''
BROWSERS = {"com.google.Chrome": ("Chrome", CHROME, CHROME_FRONT), "com.apple.Safari": ("Safari", SAFARI, SAFARI_FRONT)}

# Long, because the very first look waits while you read the Mac's permission pop-up.
PATIENCE = 60


@dataclass(frozen=True)
class Sight:
    answer: str      # one of the four answers in sites.py
    name: str        # what to call it in Brian's window
    # Kept only while you're on the page, so he can ask Claude or remember your answer.
    place: str = field(default="", compare=False)
    title: str = field(default="", compare=False)
    can_ask: bool = field(default=False, compare=False)
    why: str = field(default="", compare=False)


@dataclass(frozen=True)
class Window:
    """A window on the Mac's screen, front to back. No titles, no pictures."""
    number: int
    pid: int
    app: str
    box: tuple       # left, top, right, bottom


@dataclass(frozen=True)
class Page:
    """The front tab of one browser window."""
    number: int
    box: tuple
    sight: Sight
    proof: bool = False      # Safari itself labelled this window private
    extra: str = ""          # what Safari adds around the page title in the window's name


def showing(windows, index, screens):
    """How much of a window you can really see, from 0 to 1."""
    left, top, right, bottom = windows[index].box
    covers = [w.box for w in windows[:index]]
    steps, seen = 24, 0
    for i in range(steps):
        x = left + (right - left) * (i + 0.5) / steps
        for j in range(steps):
            y = top + (bottom - top) * (j + 0.5) / steps
            on = lambda b: b[0] <= x < b[2] and b[1] <= y < b[3]
            seen += any(map(on, screens)) and not any(map(on, covers))
    return seen / steps ** 2


def still_visible(windows, screens):
    return [w for i, w in enumerate(windows) if showing(windows, i, screens) >= ENOUGH_SHOWING]


def ask_browser(bundle_id):
    """Returns (pages, problem). problem is None when it went well."""
    browser, every_window, front_window = BROWSERS[bundle_id]
    cannot_read = Sight(sites.UNSURE, f"{browser}, but I can't read this window")
    try:
        done = _osascript(every_window)
        if "-1743" in done.stderr:
            return [], Sight(sites.UNSURE, f"{browser}, but I need permission to see it")
        pages = read_pages(done.stdout) if done.returncode == 0 else []
        if pages:
            return pages, None
        done = _osascript(front_window)
    except (OSError, subprocess.TimeoutExpired):
        return [], Sight(sites.UNSURE, f"{browser}, but it isn't answering me")
    if done.returncode != 0:
        return [], cannot_read
    address, _, title = done.stdout.strip().partition("\n")
    return ([Page(-1, (-1, -1, -1, -1), _judge(address, title))] if address else []), None


def _osascript(script):
    return subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=PATIENCE)


def _judge(address, title):
    if address.startswith("PRIVATE"):
        return Sight(sites.IGNORE, "something private")
    answer, name = sites.judge_site(address, title)
    if answer == sites.IGNORE or "." not in name or " " in name:
        return Sight(answer, name)
    personal = sites.too_personal(title)
    return Sight(answer, name, name, title, can_ask=answer == sites.UNSURE and bool(title) and not personal,
                 why="looks personal, so I won't ask Claude" if personal and answer == sites.UNSURE else "")


def _number(text):
    try:
        return int(float(text))
    except (ValueError, OverflowError):
        return -1


def read_pages(text):
    pages = []
    for row in text.split(ROW):
        parts = row.strip("\n").split(FIELD)
        if len(parts) != 8:
            continue
        box = tuple(_number(p) for p in parts[1:5])
        title, window_name = parts[6], parts[7]
        extra = window_name.replace(title, "", 1) if title and title in window_name else "(different)" if window_name else ""
        pages.append(Page(_number(parts[0]), box, _judge(parts[5], title), parts[5] == "PRIVATE!", extra))
    return pages


def match(windows, pages):
    """Works out which page is in which window on screen. {window number: sight}"""
    left, found = list(pages), {}
    for w in windows:                       # front to back, same as the browser's own order
        page = next((p for p in left if p.number == w.number), None) or next(
            (p for p in left if all(abs(a - b) <= 8 for a, b in zip(p.box, w.box))), None)
        if page:
            left.remove(page)
            found[w.number] = page.sight
    spare = [w for w in windows if w.number not in found]
    if left and len(left) == len(spare):    # couldn't pair them by place, so pair them by order
        found.update({w.number: p.sight for w, p in zip(spare, left)})
    return found


def look_at_app(name):
    answer, shown = sites.judge_app(name)
    if answer == sites.IGNORE:
        return Sight(answer, shown)
    return Sight(answer, shown, "app: " + name.strip().lower(), "", can_ask=answer == sites.UNSURE and bool(name.strip()))


def decide(front, beside):
    """front is what you're in. beside is everything else you can still see."""
    if front.answer in (sites.IGNORE, sites.DRIFT):
        return front                        # private in front: he looks away completely
    for sight in beside:
        if sight.answer == sites.DRIFT:
            return replace(sight, name=f"{sight.name} still on screen")
    return front


def whole_picture(front_pid, front_name, windows, screens, browser_pids, ask=ask_browser, note=None,
                  recall=lambda sight: sight, safari_checked=True, safari_proved=lambda: None):
    """Everything together. Returns (sight, question).

    browser_pids is {pid: bundle id} for open browsers. recall() swaps in anything
    he already knows about a page. question is one page worth asking Claude about,
    or None. note, if given, is a list that collects counts and sizes for fault
    finding, never a site, a title or an app name.
    """
    note = [] if note is None else note
    in_front = front_pid in browser_pids
    front = Sight(sites.UNSURE, "a browser with no page open") if in_front else recall(look_at_app(front_name))
    if front.answer in (sites.IGNORE, sites.DRIFT):
        return front, None

    def known(page, bundle):
        sight = page.sight
        if bundle == "com.apple.Safari" and sight.can_ask and not safari_checked:
            sight = replace(sight, can_ask=False, why="not sure. Open a private Safari window once, so I know I can spot them")
        return recall(sight)

    visible = still_visible(windows, screens)
    beside = []
    for pid, bundle in browser_pids.items():
        if pid != front_pid and not any(w.pid == pid for w in visible):
            continue                        # nothing of it on show, so it isn't asked
        pages, problem = ask(bundle)
        if any(p.proof for p in pages):
            safari_proved()
        pages = [replace(p, sight=known(p, bundle)) for p in pages]
        mine = [w for w in windows if w.pid == pid]
        by_window = match(mine, pages)
        note.append(f"{BROWSERS[bundle][0]}: {len(mine)} windows on screen, {len(pages)} pages, {len(by_window)} paired, "
                    f"window boxes {[(w.number, *map(int, w.box)) for w in mine]}, page boxes {[(p.number, *p.box) for p in pages]}, "
                    f"private {[p.sight.answer == sites.IGNORE for p in pages]}, Safari's own additions {[p.extra for p in pages]}, "
                    f"problem: {problem.name if problem else 'none'}")
        front_number = None
        if pid == front_pid:
            front_number = next((w.number for w in mine if w.number in by_window), None)
            if problem:
                front = problem
            elif front_number is not None:
                front = by_window[front_number]
            elif pages:
                front = pages[0].sight
            elif mine:                      # a window is there, but it gave no page
                front = Sight(sites.UNSURE, f"{BROWSERS[bundle][0]}, but I can't read this window")
        beside += [by_window[w.number] for w in visible
                   if w.pid == pid and w.number in by_window and w.number != front_number]
    if front.answer == sites.IGNORE:
        return front, None
    # Side windows of apps he doesn't know aren't worth a question. Web pages are.
    question = next((s for s in [front, *beside] if s.can_ask), None)
    beside += [recall(look_at_app(w.app)) for w in visible if w.pid != front_pid and w.pid not in browser_pids]
    return decide(front, beside), question


def safari_version():
    import plistlib
    try:
        with open("/Applications/Safari.app/Contents/Info.plist", "rb") as f:
            return str(plistlib.load(f)["CFBundleShortVersionString"])
    except Exception:
        return "unknown"
