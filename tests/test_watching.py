"""Run with: python -m unittest discover tests"""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from heckler import look, moods, sites, watcher
from heckler.sites import DRIFT, IGNORE, UNSURE, WORK


class Rules(unittest.TestCase):
    def check(self, answer, pages):
        for page in pages.split():
            self.assertEqual(sites.judge_site("https://" + page)[0], answer, page)

    def test_fine(self):
        self.check(WORK, """claude.ai/chat/1 chatgpt.com/ gemini.google.com/app www.google.com/search?q=cricket
            www.google.co.in/ docs.google.com/document/d/1 docs.google.com/spreadsheets/d/1 drive.google.com/drive
            www.linkedin.com/feed/ in.linkedin.com/in/x word-edit.office.com/a example.com/report.pdf
            console.aws.amazon.com/ec2 github.com/x/y""")
        self.assertEqual(sites.judge_site("file:///Users/me/a.pdf")[0], WORK)

    def test_not_fine(self):
        self.check(DRIFT, """www.netflix.com/browse www.netflix.com/watch/81 www.instagram.com/ m.facebook.com/ x.com/home
            twitter.com/a www.reddit.com/r/x old.reddit.com/ www.hotstar.com/in www.jiohotstar.com/ www.primevideo.com/
            www.sonyliv.com/ www.zee5.com/ tv.apple.com/in www.amazon.in/dp/1 www.amazon.co.uk/ www.flipkart.com/
            www.myntra.com/ www.disneyplus.com/ play.max.com/ www.twitch.tv/x www2.hm.com/en_in www.crunchyroll.com/""")

    def test_every_line_of_the_list_works(self):
        names, addresses, parts = sites.read_list()
        self.assertGreater(len(names) + len(addresses), 200)
        for page in [n + ".com" for n in names] + sorted(addresses) + [h + p + "/x" for h, ps in parts.items() for p in ps]:
            for start in ("https://", "https://www."):
                self.assertEqual(sites.judge_site(start + page)[0], DRIFT, page)

    def test_list_does_not_spill_over(self):
        self.check(UNSURE, """www.youtube.com/watch?v=1 www.youtube.com/ www.nytimes.com/2026/business www.bbc.co.uk/news
            booking.com/ medium.com/ web.telegram.org/ open.spotify.com/ dev.epicgames.com/docs www.quora.com/ stage.com/""")
        self.check(WORK, "www.linkedin.com/feed/ www.linkedin.com/games/ claude.ai/ docs.google.com/document/d/1")
        self.check(DRIFT, """store.steampowered.com/app/1 www.chess.com/play lichess.org/ www.youtube.com/shorts/abc
            www.nytimes.com/games/wordle www.cricbuzz.com/live www.swiggy.com/ www.swiggy.in/ poki.com/en""")
        self.assertEqual(sites.judge_site("https://www.pornsite.com/")[1], "an adult site")

    def test_your_own_lines_are_understood(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "list.txt"
            f.write_text("# note\nMySite\n https://www.Example.com/ \na.com/fun # why\nnot a site\n\n")
            self.assertEqual(sites.read_list(f), ({"mysite"}, {"example.com"}, {"a.com": ["/fun"]}))
            self.assertEqual(sites.read_list(f.with_name("gone.txt")), (set(), set(), {}))

    def test_not_sure(self):
        self.check(UNSURE, """www.youtube.com/watch?v=1 web.whatsapp.com/ timesofindia.indiatimes.com/ news.google.com/
            shopping.google.com/ business.facebook.com/ sellercentral.amazon.in/home myworksite.com/ notnetflix.example.org/
            netflixtechblog.com/ linkedin.com.evil.example/ open.spotify.com/""")
        for odd in ("chrome://newtab/", "about:blank", "favorites://", "", "http://[bad", "nonsense"):
            self.assertEqual(sites.judge_site(odd)[0], UNSURE, odd)

    def test_private_things_are_ignored_and_never_named(self):
        self.check(IGNORE, """mail.google.com/mail/u/0 outlook.live.com/mail accounts.google.com/x netbanking.hdfcbank.com/
            www.hdfcbank.bank.in/ www.icicibank.com/ www.onlinesbi.sbi/ www.paypal.com/ groww.in/ www.practo.com/
            www.1mg.com/ www.nhs.uk/conditions my.1password.com/ www.netflix.com/login www.amazon.in/ap/signin
            login.example.com/ example.com/reset-password example.com/checkout/1 www.apollohospitals.com/""")
        self.assertEqual(sites.judge_site("https://example.com/a", "Change your password"), (IGNORE, "something private"))
        self.assertNotIn("hdfc", sites.judge_site("https://www.hdfcbank.com/")[1])

    def test_apps(self):
        for name, answer in {"Microsoft Word": WORK, "Finder": WORK, "Preview": WORK, "Claude": WORK, "Netflix": DRIFT,
                             "TV": DRIFT, "Prime Video": DRIFT, "WhatsApp": UNSURE, "Firefox": UNSURE, "Mail": IGNORE,
                             "Microsoft Outlook": IGNORE, "Passwords": IGNORE, "loginwindow": IGNORE}.items():
            self.assertEqual(sites.judge_app(name)[0], answer, name)

    def test_no_site_is_on_two_lists(self):
        self.assertFalse(set(sites.DRIFT_BRANDS) & set(sites.IGNORE_BRANDS))
        self.assertFalse({sites.brand(h) for h in sites.WORK_HOSTS} & set(sites.DRIFT_BRANDS) - {"amazon"})


SCREEN = [(0, 0, 1440, 900)]
LEFT, RIGHT, ALL = (0, 30, 720, 900), (720, 30, 1440, 900), (0, 30, 1440, 900)
SAFARI, WORD, OTHER = 10, 20, 30
NETFLIX, DOCS = "https://www.netflix.com/watch/1", "https://docs.google.com/document/d/1"


def row(number, box, url, title="t", window_name=""):
    return look.FIELD.join([str(number), *map(str, box), url, title, window_name]) + look.ROW


class Looking(unittest.TestCase):
    def see(self, windows, pages, front=SAFARI, name="Safari", problem=None):
        """windows: (number, pid, app, box) front to back. pages: (number, box, url)."""
        self.asked = []

        def ask(bundle):
            self.asked.append(bundle)
            return look.read_pages("".join(row(*p) for p in pages)), problem
        return look.whole_picture(front, name, [look.Window(*w) for w in windows], SCREEN,
                                  {SAFARI: "com.apple.Safari"}, ask)[0]

    def test_netflix_beside_docs_still_counts(self):
        sight = self.see([(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", RIGHT)], [(1, LEFT, DOCS), (2, RIGHT, NETFLIX)])
        self.assertEqual(sight, look.Sight(DRIFT, "netflix.com still on screen"))

    def test_netflix_beside_word_still_counts(self):
        sight = self.see([(5, WORD, "Microsoft Word", LEFT), (2, SAFARI, "Safari", RIGHT)], [(2, RIGHT, NETFLIX)], WORD, "Microsoft Word")
        self.assertEqual(sight.answer, DRIFT)

    def test_netflix_app_beside_docs_counts(self):
        sight = self.see([(1, SAFARI, "Safari", LEFT), (9, OTHER, "TV", RIGHT)], [(1, LEFT, DOCS)])
        self.assertEqual(sight.answer, DRIFT)

    def test_covered_or_minimised_netflix_does_not_count(self):
        covered = self.see([(1, SAFARI, "Safari", ALL), (2, SAFARI, "Safari", RIGHT)], [(1, ALL, DOCS), (2, RIGHT, NETFLIX)])
        self.assertEqual(covered, look.Sight(WORK, "docs.google.com"))
        minimised = self.see([(1, SAFARI, "Safari", ALL)], [(1, ALL, DOCS), (2, RIGHT, NETFLIX)])
        self.assertEqual(minimised.answer, WORK)
        sliver = self.see([(1, SAFARI, "Safari", (0, 30, 1300, 900)), (2, SAFARI, "Safari", ALL)],
                          [(1, (0, 30, 1300, 900), DOCS), (2, ALL, NETFLIX)])
        self.assertEqual(sliver.answer, WORK)

    def test_hidden_browser_is_not_even_asked(self):
        self.see([(5, WORD, "Microsoft Word", ALL), (2, SAFARI, "Safari", RIGHT)], [], WORD, "Microsoft Word")
        self.assertEqual(self.asked, [])

    def test_private_in_front_means_he_looks_away(self):
        windows = [(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", RIGHT)]
        for front in ("PRIVATE", "https://www.hdfcbank.com/"):
            self.assertEqual(self.see(windows, [(1, LEFT, front), (2, RIGHT, NETFLIX)]).answer, IGNORE)
        mail = self.see([(5, WORD, "Mail", LEFT), (2, SAFARI, "Safari", RIGHT)], [(2, RIGHT, NETFLIX)], WORD, "Mail")
        self.assertEqual((mail.answer, self.asked), (IGNORE, []))

    def test_unsure_window_at_the_side_changes_nothing(self):
        sight = self.see([(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", RIGHT)],
                         [(1, LEFT, DOCS), (2, RIGHT, "https://www.youtube.com/watch?v=1")])
        self.assertEqual(sight.answer, WORK)

    def test_windows_matched_by_place_when_numbers_differ(self):
        sight = self.see([(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", RIGHT)], [(901, LEFT, DOCS), (902, RIGHT, NETFLIX)])
        self.assertEqual(sight.answer, DRIFT)

    def test_front_window_is_the_one_on_top(self):
        sight = self.see([(2, SAFARI, "Safari", ALL), (1, SAFARI, "Safari", ALL)], [(1, ALL, NETFLIX), (2, ALL, DOCS)])
        self.assertEqual(sight.answer, WORK)

    def test_off_screen_part_does_not_count(self):
        far = (1300, 30, 2020, 900)
        sight = self.see([(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", far)], [(1, LEFT, DOCS), (2, far, NETFLIX)])
        self.assertEqual(sight.answer, WORK)

    def test_unmatched_front_window_still_read(self):
        self.assertEqual(self.see([], [(7, ALL, NETFLIX)]).answer, DRIFT)

    def ask(self, **kw):
        with mock.patch.object(look.subprocess, "run", **kw):
            return look.ask_browser("com.google.Chrome")

    def test_problems_leave_you_alone(self):
        def done(code, err):
            return subprocess.CompletedProcess([], code, "", err)
        pages, refused = self.ask(return_value=done(1, "Not authorized to send Apple events to Google Chrome. (-1743)"))
        self.assertIn("permission", refused.name)
        self.assertEqual((pages, refused.answer), ([], UNSURE))
        self.assertEqual(self.ask(return_value=done(1, "boom"))[1].answer, UNSURE)
        self.assertEqual(self.ask(return_value=done(0, "")), ([], None))
        for problem in (OSError(), subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(self.ask(side_effect=problem)[1].answer, UNSURE)
        self.assertEqual(self.see([(1, SAFARI, "Safari", ALL)], [], problem=refused), refused)

    def test_backup_question_when_the_full_one_fails(self):
        def done(code, out, err=""):
            return subprocess.CompletedProcess([], code, out, err)
        for first in (done(0, "\n"), done(1, "", "syntax error")):
            pages, problem = self.ask(side_effect=[first, done(0, NETFLIX + "\nNetflix\n")])
            self.assertEqual((pages[0].sight.answer, problem), (DRIFT, None))
            self.assertEqual(look.match([look.Window(1, SAFARI, "Safari", ALL)], pages)[1].answer, DRIFT)
        pages, _ = self.ask(side_effect=[done(0, ""), done(0, "PRIVATE\n")])
        self.assertEqual(pages[0].sight.answer, IGNORE)

    def test_paired_by_order_when_places_differ(self):
        sight = self.see([(1, SAFARI, "Safari", LEFT), (2, SAFARI, "Safari", RIGHT)],
                         [(901, (0, 0, 5, 5), DOCS), (902, (9, 9, 12, 12), NETFLIX)])
        self.assertEqual(sight.answer, DRIFT)

    def test_fault_notes_never_name_what_you_look_at(self):
        note = []
        look.whole_picture(WORD, "Microsoft Word", [look.Window(5, WORD, "Microsoft Word", LEFT), look.Window(2, SAFARI, "Safari", RIGHT)],
                           SCREEN, {SAFARI: "com.apple.Safari"}, lambda b: (look.read_pages(row(2, RIGHT, NETFLIX, "Secret title")), None), note)
        self.assertTrue(note)
        for word in ("netflix", "Secret", "Word", "http"):
            self.assertNotIn(word, "".join(note))

    def test_nonsense_rows_are_skipped(self):
        self.assertEqual(look.read_pages("rubbish" + look.ROW + "\n"), [])


class Timing(unittest.TestCase):
    def run_for(self, w, answer, seconds):
        return [w.tick(answer, 1 / 24) for _ in range(round(seconds * 24))][-1]

    def test_stares_at_once_then_angry_then_whip_then_smug(self):
        w = watcher.Watcher()
        self.assertEqual(w.tick(DRIFT, 1 / 24), moods.STARE)
        self.assertEqual(self.run_for(w, DRIFT, 5.5), moods.STARE)
        self.assertEqual(self.run_for(w, DRIFT, 1), moods.ANGRY)
        self.assertEqual(self.run_for(w, DRIFT, 10), moods.WHIP)
        self.assertEqual(self.run_for(w, DRIFT, 600), moods.WHIP)
        self.assertEqual(self.run_for(w, WORK, 1), moods.SMUG)
        self.assertEqual(self.run_for(w, WORK, 5), moods.ASLEEP)

    def test_a_quick_mistake_is_forgiven(self):
        w = watcher.Watcher()
        self.run_for(w, DRIFT, 2)
        self.assertEqual(self.run_for(w, WORK, 0.1), moods.ASLEEP)

    def test_unsure_and_private_leave_you_alone(self):
        for answer in (UNSURE, IGNORE):
            w = watcher.Watcher()
            self.run_for(w, DRIFT, 30)
            self.assertEqual(self.run_for(w, answer, 0.1), moods.ASLEEP)
            self.assertEqual(self.run_for(w, answer, 600), moods.ASLEEP)

    def test_mac_asleep_does_not_count(self):
        w = watcher.Watcher()
        w.tick(DRIFT, 36000)
        self.assertEqual(w.mood, moods.STARE)


if __name__ == "__main__":
    unittest.main()
