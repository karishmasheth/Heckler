"""Run with: python -m unittest discover tests. Never contacts Claude and never costs anything."""
import io
import json
import pathlib
import sys
import tempfile
import unittest
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from heckler import look, memory, think

VIDEO, CRICKET = "How AI agents work - YouTube", "India v Australia highlights - YouTube"


def reply(verdict="work", scope="this_page", tokens=(500, 20)):
    return {"content": [{"type": "text", "text": json.dumps({"verdict": verdict, "applies_to": scope})}],
            "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1]}, "stop_reason": "end_turn"}


class Folder(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.dir = pathlib.Path(holder.name)


class Remembering(Folder):
    def new(self):
        return memory.Memory(self.dir / "memory.json")

    def test_decisions_belong_to_a_task_and_a_page(self):
        m = self.new()
        m.set_task("Researching  AI")
        m.remember_decision(m.task, "youtube.com", VIDEO, "work", True)
        again = self.new()
        self.assertEqual(again.task, "Researching AI")
        self.assertEqual(again.decided("youtube.com", "(3) " + VIDEO), "work")
        self.assertIsNone(again.decided("youtube.com", CRICKET))    # one video never clears all of YouTube
        again.set_task("Accounts")
        self.assertIsNone(again.decided("youtube.com", VIDEO))

    def test_whole_site_answers(self):
        m = self.new()
        m.remember_decision("", "myworksite.com", "Home", "work", True)
        m.remember_decision("", "news.in", "Home", "drift", False)
        self.assertEqual(m.decided("myworksite.com", "Pricing"), "work")
        self.assertIsNone(m.decided("news.in", "Budget"))

    def test_answer_for_an_old_task_is_dropped(self):
        m = self.new()
        m.set_task("new")
        m.remember_decision("old", "a.com", "x", "work", True)
        self.assertIsNone(m.decided("a.com", "x"))

    def test_this_is_work(self):
        m = self.new()
        m.remember_work("youtube.com", VIDEO)
        m.remember_work("amazon.in", "Shoes")
        self.assertTrue(m.you_said_work("youtube.com", VIDEO))
        self.assertFalse(m.you_said_work("youtube.com", CRICKET))
        self.assertTrue(m.you_said_work("amazon.in", "Hats"))
        m.forget_answers()
        self.assertFalse(m.you_said_work("amazon.in", "Hats"))

    def test_file_is_not_a_list_of_what_you_visited(self):
        m = self.new()
        m.remember_work("youtube.com", VIDEO)
        m.remember_decision("", "secretsite.com", "Secret page", "work", False)
        text = m.file.read_text().lower()
        for word in ("youtube", "agents", "secret"):
            self.assertNotIn(word, text)

    def test_yesterdays_task_is_cleared(self):
        m = self.new()
        m.set_task("old thing")
        m.data["task_day"] = "2020-01-01"
        m.save()
        self.assertEqual(self.new().task, "")

    def test_broken_files_and_old_files(self):
        for junk in ("{oops", "[]", "", '{"decided": 5, "hide_until_drift": true}'):
            (self.dir / "memory.json").write_text(junk)
            self.assertEqual(self.new().data, memory.DEFAULTS)


class Spending(Folder):
    def test_limit_can_never_be_passed(self):
        p, asked = memory.Purse(self.dir / "s.json"), 0
        while p.set_aside(0.01):
            p.settle(0.0004)
            asked += 1
            self.assertLess(asked, 1000)
        self.assertLessEqual(p.spent(), 0.01)
        self.assertGreater(asked, 20)

    def test_new_day_starts_again(self):
        p = memory.Purse(self.dir / "s.json")
        p.file.write_text(json.dumps({"day": "2020-01-01", "spent": 9}))
        self.assertEqual(p.spent(), 0)

    def test_broken_count_means_no_spending(self):
        p = memory.Purse(self.dir / "s.json")
        for junk in ("{", "[]", '{"day": 1}', '{"day": "x", "spent": NaN}'):
            p.file.write_text(junk)
            self.assertFalse(p.set_aside(100), junk)

    def test_zero_means_never_ask(self):
        self.assertFalse(memory.Purse(self.dir / "s.json").set_aside(0))


class Asking(Folder):
    def test_only_three_facts_are_sent(self):
        body = think.build_request("research", "youtube.com", "Call me@x.com on 98765 43210 now")
        facts = json.loads(body["messages"][0]["content"])
        self.assertEqual(facts, {"site_or_app": "youtube.com", "page_title": "Call [removed] on [removed] now", "task": "research"})
        self.assertEqual(body["model"], "claude-haiku-5-5")

    def test_reads_the_answer_and_the_cost(self):
        answer, whole, cost = think.ask("t", "p", "x", "k", send=lambda b, k: reply("distraction", "whole_site"))
        self.assertEqual((answer, whole), ("drift", True))
        self.assertAlmostEqual(cost, 500 * 0.1e-6 + 20 * 0.5e-6)

    def fail(self, problem):
        def send(body, key):
            if isinstance(problem, Exception):
                raise problem
            return problem
        with self.assertRaises(think.Trouble) as caught:
            think.ask("t", "p", "x", "k", send=send)
        return caught.exception

    def test_every_problem_becomes_trouble(self):
        def http(code, message="no"):
            return urllib.error.HTTPError("u", code, "m", {}, io.BytesIO(json.dumps({"error": {"message": message}}).encode()))
        self.assertTrue(self.fail(http(401)).key_problem)
        self.assertIn("credit", self.fail(http(400, "Your credit balance is too low")).message)
        for code in (429, 500, 529, 302):
            self.assertFalse(self.fail(http(code)).billed)
        self.assertFalse(self.fail(urllib.error.URLError(OSError("no internet"))).billed)
        self.assertTrue(self.fail(TimeoutError()).billed)
        for odd in ({}, [], None, {"usage": {"input_tokens": 1, "output_tokens": 1}, "content": []},
                    dict(reply(), content=[{"type": "text", "text": "{cut o"}]), reply("maybe")):
            self.assertTrue(self.fail(odd).billed, odd)

    def test_private_file_is_read(self):
        f = self.dir / ".env"
        self.assertEqual(think.settings(f), ("", 0.05))
        f.write_text('# hi\nANTHROPIC_API_KEY="abc"\nHECKLER_DAILY_LIMIT_USD=0.2\n')
        self.assertEqual(think.settings(f), ("abc", 0.2))
        for bad in ("lots", "-1", "nan", "inf"):
            f.write_text(f"HECKLER_DAILY_LIMIT_USD={bad}\n")
            self.assertEqual(think.settings(f)[1], 0.05, bad)


class Deciding(Folder):
    def setUp(self):
        super().setUp()
        self.memory = memory.Memory(self.dir / "m.json")
        self.purse = memory.Purse(self.dir / "s.json")
        self.now, self.asked, self.key, self.limit, self.result = 0.0, [], "k", 0.05, ("drift", False, 0.0001)

        def ask(task, place, title, key):
            self.asked.append((task, place, title))
            if isinstance(self.result, Exception):
                raise self.result
            return self.result
        self.thinker = think.Thinker(self.memory, self.purse, ask, lambda: (self.key, self.limit), lambda: self.now,
                                     lambda job, *a: job(*a))

    def stay(self, title, seconds=3):
        for _ in range(seconds + 1):
            if self.memory.decided("youtube.com", title):
                return
            words = self.thinker.consider("youtube.com", title)
            self.now += 1
        return words

    def test_asks_once_then_remembers(self):
        self.stay(CRICKET, 20)
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(self.memory.decided("youtube.com", CRICKET), "drift")
        self.assertAlmostEqual(self.purse.spent(), 0.0001)

    def test_flicking_past_costs_nothing(self):
        for i in range(20):
            self.stay(f"video {i}", 0)
        self.assertEqual(self.asked, [])

    def test_no_key_no_question(self):
        self.key = ""
        self.assertEqual(self.stay(CRICKET), "")
        self.assertEqual(self.asked, [])

    def test_limit_stops_questions(self):
        self.limit = 0.0001
        self.assertIn("used up", self.stay(CRICKET))
        self.assertEqual((self.asked, self.purse.spent()), ([], 0))

    def test_no_internet_waits_a_minute_and_costs_nothing(self):
        self.result = think.Trouble("I can't reach Claude")
        self.assertIn("Leaving you alone", self.stay(CRICKET, 30))
        self.assertEqual((len(self.asked), self.purse.spent()), (1, 0))
        self.stay(CRICKET, 60)
        self.assertEqual(len(self.asked), 2)

    def test_bad_key_is_not_tried_again_until_changed(self):
        self.result = think.Trouble("no", key_problem=True)
        self.stay(CRICKET, 300)
        self.assertEqual(len(self.asked), 1)
        self.key, self.result = "new", ("drift", False, 0.0001)
        self.stay(CRICKET, 5)
        self.assertEqual(len(self.asked), 2)


class Privacy(unittest.TestCase):
    ALL = (0, 30, 1440, 900)

    def question(self, url, title, safari_checked=True, window_name=""):
        proved = []
        text = look.FIELD.join(["1", *map(str, self.ALL), url, title, window_name]) + look.ROW
        sight, question = look.whole_picture(10, "Safari", [look.Window(1, 10, "Safari", self.ALL)], [(0, 0, 1440, 900)],
                                             {10: "com.apple.Safari"}, lambda b: (look.read_pages(text), None),
                                             safari_checked=safari_checked, safari_proved=lambda: proved.append(1))
        return sight, question, bool(proved)

    def test_unclear_pages_become_questions(self):
        self.assertEqual(self.question("https://www.youtube.com/watch?v=1", VIDEO)[1].place, "youtube.com")

    def test_private_and_personal_pages_never_do(self):
        for url, title in (("https://www.hdfcbank.com/", "x"), ("https://mail.google.com/", "x"), ("https://a.com/login", "x"),
                           ("https://a.com/", "Reset your password"), ("https://a.com/", "Living with diabetes"),
                           ("https://a.com/", "Blood test results"), ("https://a.com/", "Inbox - k@a.com"),
                           ("https://a.com/", "Your loan statement"), ("PRIVATE!", ""), ("PRIVATE", ""), ("chrome://newtab", "New Tab"),
                           ("https://a.com/", "")):
            self.assertIsNone(self.question(url, title)[1], (url, title))
        for app in ("Mail", "Health", "HDFC Bank", "1Password 8", "Passwords"):
            self.assertIsNone(look.whole_picture(5, app, [], [], {})[1], app)
        self.assertEqual(look.whole_picture(5, "WhatsApp", [], [], {})[1].place, "app: whatsapp")

    def test_safari_pages_wait_for_proof(self):
        sight, question, proved = self.question("https://www.youtube.com/watch?v=1", VIDEO, safari_checked=False)
        self.assertIsNone(question)
        self.assertIn("private Safari window", sight.why)
        self.assertTrue(self.question("PRIVATE!", "", False)[2])
        self.assertFalse(self.question("PRIVATE", "", False)[2])

    def test_no_key_can_reach_github(self):
        ignored = (ROOT / ".gitignore").read_text().split()
        self.assertIn(".env", ignored)
        self.assertIn("data/", ignored)
        files = [f for f in ROOT.rglob("*") if f.is_file() and f.suffix in (".py", ".sh", ".md", ".txt", ".example")
                 and ".venv" not in f.parts and "data" not in f.parts]
        self.assertGreater(len(files), 10)
        for f in files:
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"sk-ant-[A-Za-z0-9]{6}", f)


if __name__ == "__main__":
    unittest.main()
