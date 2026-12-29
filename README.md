# Heckler

Brian is a cartoon brain in a jar who lives at the bottom of your Mac's screen. While you work, he dozes. When you wander off to Netflix or Instagram, he opens one eye, goes red, bangs on the glass and gets the whip out. When you go back, he looks very pleased with himself.

![Brian half asleep, staring, angry, smug and whipping](docs/brian.png)

He can't block your clicks or typing, even mid-whip. Everything goes straight through him. Only his speech bubble takes clicks, and it's there only while he's cross.

## Is this AI?

Mostly, no. **Simple rules do nearly all the work**: a plain list of distracting sites and a clock. That part is free, works offline and runs entirely on your Mac.

AI only helps with pages the rules can't judge, like YouTube, where one video is research and the next is cricket highlights. It's optional and off until you add your own Claude API key. Without a key, Brian leaves unclear pages alone.

## Get him on your Mac

You need a Mac, and Chrome or Safari. **He doesn't run on Windows or Linux** ([why](#windows-and-linux)).

1. Press **Cmd + Space**, type **Terminal** and press Enter.
2. Paste this whole line and press Enter:

```
mkdir -p ~/Heckler && curl -fsSL https://github.com/karishmasheth/Heckler/archive/refs/heads/main.tar.gz | tar xz --strip-components=1 -C ~/Heckler && bash ~/Heckler/start.sh
```

3. If you don't have Python, he tells you where to get it, free. Install it, then paste the line again.
4. The first time, setup takes about a minute. Then a small box opens and Brian appears bottom right.
5. When you first use Chrome or Safari, your Mac asks if Terminal may control it. Click **Allow**. Brian only reads each window's front tab address and title, and whether the window is private.

Keep the Terminal window open while he's running. If you clicked Don't Allow by mistake, go to System Settings > Privacy & Security > Automation and switch it on under Terminal.

**To start him again another day,** paste this into Terminal:

```
bash ~/Heckler/start.sh
```

**To update him,** quit him and paste the long line again. It replaces `distractions.txt`, so keep a copy if you've changed it. **To remove him,** quit him and drag the `Heckler` folder from your home folder to the Bin.

## Use him

Each time he starts, a small box asks what you're working on. It's optional. Press **Start working** and the box stays closed until you open it from the 🧠 at the top of your screen.

When he catches you, a speech bubble gives you two answers to click: **This is work** or **I'm taking a break for 10 mins**. Everything else is under the 🧠.

![Brian asking which is it: this is work, or I'm taking a break for 10 mins](docs/bubble.png)

| Option | What it does |
|---|---|
| **This is work** | Allows the site you're on for your current task. On YouTube, it allows just that video |
| **I'm taking a break for 10 mins** / **Pause** | He stops looking at anything |
| **Hide him until I drift** | He only appears when you slip |
| **Open Brian's box** | Change your task, hide him, pause or quit. If you can't find the 🧠, run `start.sh` again to open it |
| **Try a mood** | See each of his faces |

He stares straight away, gets angry after 6 seconds and whips after 16. A distraction still counts if you can see it beside your work.

**To change what he minds,** edit `distractions.txt`, one site per line, then restart him.

## Turn on the AI part (optional)

1. Make an API key at [platform.claude.com](https://platform.claude.com/). It's paid for separately from a Claude subscription.
2. In Terminal, run `bash ~/Heckler/set-key.sh` and paste the key when asked. It's saved in a private `.env` file that Git ignores, then tested with two real questions.

It uses Claude Haiku 5.5. A question should cost roughly $0.00006, which is an estimate. He stops asking once he has spent $0.05 in a day. You can change that number in `.env`.

## Privacy

- He sees app names, window positions, web addresses and tab titles. No screenshots, nothing you type, nothing inside a page.
- Bank, health, email, password and private windows are ignored. He recognises them from lists and keywords, so an unusual one could be missed.
- Without a key, nothing leaves your Mac. With one, Claude gets the site or app name, the page title and your task, and only for unclear pages. Never the full address.
- What he remembers stays in the `data` folder on your Mac. Pages are stored as scrambled codes, not names.
- Safari has no official way to say a window is private, so he goes by the window's name. He won't send any Safari page to Claude until he has spotted one private window on your Mac.

## How it works

One agent on a timer, with four tools. The code picks the order, not the AI.

| Tool | Goes in | Comes out | File |
|---|---|---|---|
| Look | Front app, windows, tab address and title | Work, distraction, not sure or private | `look.py`, `sites.py` |
| Ask Claude | Site, title, task | Work or distraction | `think.py` |
| Change mood | A mood | Brian moves | `moods.py`, `drawing.py` |
| Remember | Your task and answers | What he already knows | `memory.py` |

`watcher.py` is the clock that turns answers into moods, and `window.py` puts it all on screen.

To run the tests, which need no Mac, no key and no packages:

```
python3 -m unittest discover tests
```

## Windows and Linux

Brian is Mac only. Floating over your screen without blocking clicks, and reading the tab address from Chrome and Safari, both use tools built into macOS.

If you'd like to build a version for another system, most of him can be reused as it is: the drawing, moods, clock, site rules, memory and the Claude part don't touch the Mac at all. `window.py` and the browser questions in `look.py` would need rewriting.

## Known gaps

- Tried on one MacBook Air, with Safari. Chrome, second screens, full-screen video and battery use haven't been properly tested.
- The AI part has automatic tests, but hasn't been tried with a real key yet.
- He can't notice a video playing in a tab you can't see, or in a small floating window.
- WhatsApp only shows its name, so he can't tell a work chat from a friend.

## Licence

MIT. Use it, change it, share it.
