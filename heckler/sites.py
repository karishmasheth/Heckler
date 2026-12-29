"""The plain rules. No AI, no internet, no cost.

judge_site() and judge_app() give one of four answers:
WORK, DRIFT, UNSURE (nothing here covers it) or IGNORE (private, never looked into).
"""
import pathlib
import re
from urllib.parse import urlsplit

WORK, DRIFT, UNSURE, IGNORE = "work", "drift", "unsure", "ignore"

# ---------- private things. Checked first, always. ----------
IGNORE_HOSTS = """
mail.google.com accounts.google.com myaccount.google.com passwords.google.com pay.google.com
outlook.live.com outlook.office.com outlook.office365.com outlook.cloud.microsoft
login.microsoftonline.com login.live.com account.microsoft.com mail.yahoo.com mail.proton.me
mail.zoho.com mail.zoho.in icloud.com account.apple.com appleid.apple.com
bank.in onlinesbi.com onlinesbi.sbi sbi.co.in incometax.gov.in uidai.gov.in digilocker.gov.in
cred.club nhs.uk medlineplus.gov 1mg.com
""".split()
IGNORE_BRANDS = """
paypal paytm phonepe razorpay stripe wise revolut groww zerodha upstox angelone policybazaar hsbc
citi barclays monzo amex americanexpress
practo pharmeasy apollo247 netmeds webmd mayoclinic healthline
1password lastpass bitwarden dashlane keepersecurity nordpass protonmail gmail fastmail
""".split()
IGNORE_WORDS_IN_HOST = re.compile(r"bank|health|hospital|clinic|doctor|pharma|medical|medicine|therapy|webmail")
IGNORE_HOST_STARTS = ("login.", "signin.", "auth.", "accounts.", "account.", "sso.", "id.", "mail.", "netbanking.", "secure.")
IGNORE_PATH = re.compile(
    r"/(ap/)?(log-?in|sign-?in|sign_in|passwords?|reset[-_]?password|forgot[-_]?password|otp|2fa|mfa|oauth2?|checkout|payments?|billing)(?=[/._-]|$)", re.I)
IGNORE_TITLE = re.compile(r"\b(password|passcode|sign in|log in|login|net ?banking|one[- ]time code|otp)\b", re.I)
# Not private enough to look away from, but too personal to send to Claude.
PERSONAL_TITLE = re.compile(
    r"diagnos|symptom|disease|disorder|cancer|diabet|pregnan|fertil|therap|depress|anxiety|medicat|medicine|prescription"
    r"|patient|surgery|blood test|lab report|test result|\bhiv\b|\bstd\b|suicid|self[- ]harm|\bsex|porn"
    r"|account balance|bank|statement|credit card|\bloan|insurance|salary|payslip|income tax|aadhaar|passport"
    r"|inbox|\bmail\b|\S@\S", re.I)
IGNORE_APPS = """
mail outlook spark spike airmail mimestream passwords 1password bitwarden lastpass dashlane
health loginwindow screensaverengine securityagent
""".split() + ["microsoft outlook", "keychain access", "proton mail", "system settings"]

# ---------- always fine ----------
WORK_HOSTS = """
claude.ai claude.com chatgpt.com chat.openai.com gemini.google.com notebooklm.google.com aistudio.google.com
google.com google.co.in google.co.uk docs.google.com sheets.google.com slides.google.com drive.google.com
forms.google.com calendar.google.com meet.google.com scholar.google.com colab.research.google.com
linkedin.com office.com onedrive.live.com sharepoint.com microsoft365.com m365.cloud.microsoft
notion.so notion.com figma.com canva.com github.com aws.amazon.com
""".split()
# These only count exactly, so shopping.google.com is not waved through as "google.com".
EXACT_ONLY = {"google.com", "google.co.in", "google.co.uk"}
WORK_APPS = ["claude", "chatgpt", "microsoft word", "microsoft excel", "microsoft powerpoint", "pages", "numbers",
             "keynote", "preview", "adobe acrobat", "adobe acrobat reader", "acrobat reader", "finder", "terminal", "warp",
             "code", "visual studio code", "cursor", "notes", "calendar", "textedit", "notion", "figma", "linkedin",
             "google docs", "google sheets", "google slides", "google drive", "google gemini", "gemini", "zoom.us",
             "microsoft teams"]

# ---------- never fine. The list itself is distractions.txt, so anyone can edit it. ----------
DRIFT_FILE = pathlib.Path(__file__).resolve().parent.parent / "distractions.txt"
ADULT = re.compile(r"porn|xvideos|xnxx|xhamster|redtube|onlyfans|chaturbate")
MORE_DRIFT_APPS = ["x", "tv", "apple tv", "prime video", "amazon prime video", "disney+", "hbo max", "sony liv",
                   "amazon shopping", "steam", "messenger", "epic games launcher", "battle.net", "league of legends",
                   "valorant", "chess", "xbox"]


def read_list(file=DRIFT_FILE):
    """Returns (names that count with any ending, exact addresses, {address: [parts of it]})."""
    names, addresses, parts = set(), set(), {}
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        print("I can't read distractions.txt, so I don't know what to whip for.", flush=True)
        lines = []
    for line in lines:
        entry = re.sub(r"^(https?://)?(www\.)?", "", line.split("#")[0].strip().lower()).rstrip("/")
        host, slash, path = entry.partition("/")
        if not entry or " " in entry:
            continue
        if slash:
            parts.setdefault(host, []).append("/" + path)
        elif "." in entry:
            addresses.add(entry)
        else:
            names.add(entry)
    return names, addresses, parts


DRIFT_BRANDS, DRIFT_HOSTS, DRIFT_PARTS = read_list()

# ---------- parts of those sites people work in ----------
UNSURE_HOSTS = """
business.facebook.com developers.facebook.com adsmanager.facebook.com business.instagram.com ads.reddit.com
ads.tiktok.com ads.x.com developer.x.com ads.pinterest.com business.pinterest.com
""".split()
UNSURE_STARTS = ("sellercentral.", "dev.", "seller.", "kdp.", "advertising.", "developer.", "affiliate.", "affiliate-program.", "partner.")

TWO_PART_ENDINGS = {"co.in", "net.in", "org.in", "gov.in", "ac.in", "co.uk", "org.uk", "ac.uk", "com.au", "co.jp",
                    "com.br", "com.sg", "com.hk", "com.mx", "com.tr", "com.sa", "co.nz", "co.za", "com.be"}


def _under(host, listed):
    return any(host == h or host.endswith("." + h) for h in listed)


def brand(host):
    """'www.amazon.co.uk' -> 'amazon'"""
    parts = host.split(".")
    if len(parts) > 2 and ".".join(parts[-2:]) in TWO_PART_ENDINGS:
        parts = parts[:-1]
    return parts[-2] if len(parts) >= 2 else host


def is_private(host, path, title):
    return (_under(host, IGNORE_HOSTS) or brand(host) in IGNORE_BRANDS or bool(IGNORE_WORDS_IN_HOST.search(host))
            or host.startswith(IGNORE_HOST_STARTS) or bool(IGNORE_PATH.search(path)) or bool(IGNORE_TITLE.search(title)))


def too_personal(title):
    return bool(PERSONAL_TITLE.search(title))


def judge_site(url, title=""):
    """Returns (answer, name to show). The name of a private page is never shown."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return UNSURE, "a page I can't read"
    if parts.scheme == "file":
        return WORK, "a file on your Mac"
    if parts.scheme not in ("http", "https") or not host:
        return UNSURE, "a blank or browser page"
    host = host.removeprefix("www.").removeprefix("m.")
    if is_private(host, parts.path, title):
        return IGNORE, "something private"
    if _under(host, UNSURE_HOSTS):
        return UNSURE, host
    for part in DRIFT_PARTS.get(host, []):
        if (parts.path + "/").lower().startswith(part + "/"):
            return DRIFT, host + part
    if host in WORK_HOSTS or _under(host, set(WORK_HOSTS) - EXACT_ONLY):
        return WORK, host
    known_drift = brand(host) in DRIFT_BRANDS or _under(host, DRIFT_HOSTS)
    if known_drift and host.startswith(UNSURE_STARTS):
        return UNSURE, host
    if known_drift:
        return DRIFT, host
    if ADULT.search(host):
        return DRIFT, "an adult site"
    if parts.path.lower().endswith(".pdf"):
        return WORK, "a PDF"
    return UNSURE, host


def judge_app(name):
    key = name.strip().lower()
    if key in IGNORE_APPS or IGNORE_WORDS_IN_HOST.search(key) or set(key.split()) & set(IGNORE_BRANDS):
        return IGNORE, "something private"
    if key in WORK_APPS:
        return WORK, name
    if key in MORE_DRIFT_APPS or key in DRIFT_BRANDS:
        return DRIFT, name
    return UNSURE, name
