"""
discanjateng_final.py
=====================
MERGE: Detection engine dari deepfocus.py (Script A)
       + UI/fitur dari AUTODORK-WEB discanjateng.py (Script B)

Detection engine  → deepfocus.py (TIDAK diubah)
UI/workflow       → AUTODORK-WEB (banner, tabel, Telegram notifier, Flask-callable)
AI Validation     → Gemini Layer 4 dari deepfocus.py (round-robin, cooldown)
False Positive    → Layer 1-3 dari deepfocus.py langsung di scan_url()

Usage:
  CLI   : python3 discanjateng_final.py domain.com
  Flask : from discanjateng_final import run_scan; results = run_scan("domain.com")
"""

import requests
import sys
import re
import html
import math
import time
import json
import concurrent.futures
import urllib3

from collections import deque
from datetime import datetime
from urllib.parse import urljoin, urlparse, urlunparse, unquote
from bs4 import BeautifulSoup
from threading import Lock, Event
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.columns import Columns
from rich.progress import (
    Progress, SpinnerColumn, BarColumn,
    TextColumn, TimeElapsedColumn
)
from rich.align import Align
from rich import box

from keywords import KEYWORDS
from pattern_detector import detect_deface_pattern
from hidden_detector import detect_hidden_content
from external_link_checker import detect_external_links
from baseline_compare import content_hash
from report_exporter import save_json_report

try:
    from telegram_notifier import TelegramNotifier
    _TELEGRAM_AVAILABLE = True
except ImportError:
    _TELEGRAM_AVAILABLE = False

try:
    from dotenv import load_dotenv
    import os
    load_dotenv()
    SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")
    BOT_TOKEN      = os.getenv("BOT_TOKEN", "")
    CHAT_ID        = os.getenv("CHAT_ID", "")
except Exception:
    SERPER_API_KEY = ""
    BOT_TOKEN      = ""
    CHAT_ID        = ""

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

console = Console()

# =========================
# CONFIG  (dari deepfocus.py — TIDAK DIUBAH)
# =========================

GEMINI_API_KEYS = [

GEMINI_API_KEYS = [k for k in GEMINI_API_KEYS if k]
    os.getenv("GEMINI_API_KEY_1"),
    os.getenv("GEMINI_API_KEY_2"),
    os.getenv("GEMINI_API_KEY_3"),
]

GEMINI_SCORE_MIN  = 30
GEMINI_SCORE_MAX  = 100
GEMINI_MAX_CALLS  = 50

MAX_CRAWL_DEPTH  = 4
MAX_URLS         = 8000
CRAWL_THREADS    = 16
CRAWL_TIMEOUT    = 8
CRAWL_HARD_LIMIT = 1000
THREADS          = 20
MIN_SCORE_REPORT = 10

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept":          "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

SKIP_EXTENSIONS = (
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".rar", ".7z", ".tar", ".gz",
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
    ".svg", ".ico", ".bmp",
    ".mp4", ".mp3", ".avi", ".mkv", ".mov", ".webm",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot",
    ".apk", ".exe", ".dmg",
)

DORK_PATTERNS = [
    'site:{domain} "{keyword}"',
    'site:{domain} inurl:{keyword_slug}',
    'site:{domain} intitle:"{keyword}"',
]

# =========================
# NEGATION PATTERNS  (Layer 3 — deepfocus.py)
# =========================

NEGATION_PATTERNS = [
    r"larang\w*\s+judi",     r"berantas\w*\s+judi",
    r"bahaya\s+judi",        r"anti\s+judi",
    r"cegah\w*\s+judi",      r"tindak\w*\s+judi",
    r"sidak\w*\s+judi",      r"judi\s+online\s+dilarang",
    r"terindikasi\s+judi",   r"pemberantasan\s+judi",
    r"korban\s+judi",        r"dampak\s+judi",
    r"warga\s+.{0,30}judi",  r"judi\s+.{0,30}sanksi",
    r"judi\s+.{0,30}dicoret",
    r"anti\s+pornografi",    r"uu\s+pornografi",
    r"bahaya\s+pornografi",
    r"konten\s+dewasa\s+.{0,20}disita",
    r"konten\s+dewasa\s+.{0,20}beredar",
    r"konten\s+dewasa\s+.{0,20}dilarang",
    r"pemberantasan\s+obat", r"polisi\s+.{0,20}obat\s+ilegal",
    r"obat\s+ilegal\s+.{0,20}disita",
    r"waspada\s+.{0,30}penipuan",
    r"hati.hati\s+.{0,30}penipuan",
    r"hoaks\s+.{0,30}giveaway",
    r"hoaks\s+.{0,30}hadiah",
    r"modus\s+penipuan",
    r"waspada\s+.{0,20}viagra", r"obat\s+palsu",
]
NEGATION_RADIUS = 300

# Tambahan negation v2
_EXTRA_NEG = [
    r'lawan\s+judi', r'berantas\s+pinjol', r'larang\s+asn',
    r'instruksikan\s+berantas', r'waspada\s+judi',
    r'literasi\s+keuangan', r'sanksi\s+.{0,20}judi',
    r'dicoret\s+.{0,20}judi', r'tidak\s+terlibat\s+judi',
    r'jauhi\s+judi', r'sidak\s+.{0,20}judi',
]
NEGATION_PATTERNS = NEGATION_PATTERNS + _EXTRA_NEG

# SEO_INJECTION_BYPASS sebagai set → O(1) lookup
SEO_INJECTION_BYPASS = {
    "slot gacor", "judi online", "situs judi", "casino online",
    "bandar slot", "agen judi", "akun pro", "rtp slot",
    "daftar slot", "bonus new member", "spin gratis", "maxwin",
    "bokep", "video porno", "nonton bokep", "download bokep",
    "xnxx", "xvideos",
    "jual cytotec", "jual misoprostol", "obat aborsi",
    "cara menggugurkan kandungan", "penggugur kandungan",
    "hacked by", "defaced by", "owned by", "pwned",
    "buy viagra", "cialis online", "order viagra online",
}

# =========================
# URL PATH CLASSIFIER  (Module I — deepfocus.py)
# =========================

URL_GAMBLING_PATTERNS = [
    (r'\bcasino\b',         60, "gambling",   "casino"),
    (r'\bgambling\b',       60, "gambling",   "gambling"),
    (r'\broulette\b',       55, "gambling",   "roulette"),
    (r'\bblackjack\b',      55, "gambling",   "blackjack"),
    (r'\bpoker\b',          50, "gambling",   "poker"),
    (r'\bslot[s\-]',        55, "gambling",   "slot"),
    (r'\bbetting\b',        50, "gambling",   "betting"),
    (r'\bwager',            45, "gambling",   "wager"),
    (r'\bjackpot\b',        50, "gambling",   "jackpot"),
    (r'\bsportsbook\b',     50, "gambling",   "sportsbook"),
    (r'\bkasino\b',         55, "gambling",   "kasino"),
    (r'\bkasinon\b',        55, "gambling",   "kasinon"),
    (r'\brulett[ea]?\b',    50, "gambling",   "rulett"),
    (r'\bruletka\b',        50, "gambling",   "ruletka"),
    (r'\bruleta\b',         50, "gambling",   "ruleta"),
    (r'\broleta\b',         50, "gambling",   "roleta"),
    (r'\bkasyno\b',         50, "gambling",   "kasyno"),
    (r'\bneteller\b',       55, "gambling",   "neteller"),
    (r'\bfree.?spin',       45, "gambling",   "free-spin"),
    (r'\bno.?deposit',      45, "gambling",   "no-deposit"),
    (r'\blive.?dealer',     45, "gambling",   "live-dealer"),
    (r'\breal.?money',      45, "gambling",   "real-money"),
    (r'\bonline.?casino',   60, "gambling",   "online-casino"),
    (r'\bslottica\b',       65, "gambling",   "slottica"),
    (r'\bvavada\b',         65, "gambling",   "vavada"),
    (r'\bpinup.casino',     65, "gambling",   "pinup"),
    (r'\bjoy.?casino',      65, "gambling",   "joycasino"),
    (r'\bsultan.casino',    65, "gambling",   "sultan-casino"),
    (r'\bnomad.casino',     65, "gambling",   "nomad-casino"),
    (r'\bneospin\b',        60, "gambling",   "neospin"),
    (r'\bibet\b',           55, "gambling",   "ibet"),
]

URL_PORN_PATTERNS = [
    (r'\bporn\b',           80, "pornografi", "porn"),
    (r'\bsex.?video\b',     80, "pornografi", "sex-video"),
    (r'\bxxx\b',            75, "pornografi", "xxx"),
    (r'\bhabesha.porn',     85, "pornografi", "habesha-porn"),
    (r'\bnude\b',           70, "pornografi", "nude"),
    (r'\berotic\b',         65, "pornografi", "erotic"),
]

URL_PHARMA_PATTERNS = [
    (r'\bcytotec\b',        70, "pharma_ilegal", "cytotec"),
    (r'\bmisoprostol\b',    70, "pharma_ilegal", "misoprostol"),
    (r'\bviagra\b',         65, "pharma_ilegal", "viagra"),
    (r'\bcialis\b',         65, "pharma_ilegal", "cialis"),
    (r'\bzithromax\b',      65, "pharma_ilegal", "zithromax"),
    (r'\bchloroquine\b',    60, "pharma_ilegal", "chloroquine"),
    (r'\bapotek\b',         45, "pharma_ilegal", "apotek"),
    (r'\bfarmacie\b',       45, "pharma_ilegal", "farmacie"),
    (r'\bpharmacie\b',      45, "pharma_ilegal", "pharmacie"),
]

ALL_URL_PATTERNS = URL_GAMBLING_PATTERNS + URL_PORN_PATTERNS + URL_PHARMA_PATTERNS

DEFACE_PATTERNS_REGEX = [
    r"hacked\s+by",    r"defaced\s+by",
    r"owned\s+by",     r"pwned\s+by",
    r"we\s+are\s+anonymous", r"greetz\s+to",
    r"r00t3d\s+by",    r"this\s+site\s+has\s+been\s+hacked",
    r"h4ck3d\s+by",
]

HIDDEN_CSS_PATTERNS = [
    r'display\s*:\s*none',
    r'visibility\s*:\s*hidden',
    r'opacity\s*:\s*0(?:\.0+)?(?:\s|;|")',
    r'position\s*:\s*(?:absolute|fixed).*left\s*:\s*-\d{3,}',
    r'font-size\s*:\s*0(?:px|em|rem)?(?:\s|;|")',
    r'height\s*:\s*0(?:px)?(?:\s|;|")',
    r'width\s*:\s*0(?:px)?(?:\s|;|")',
    r'clip\s*:\s*rect\s*\(\s*0',
    r'z-index\s*:\s*-\d+',
    r'color\s*:\s*(?:#fff(?:fff)?|white)',
]

JS_REDIRECT_PATTERNS = [
    r'window\.location(?:\.href)?\s*=\s*["\']https?://',
    r'window\.location\.replace\s*\(\s*["\']https?://',
    r'window\.location\.assign\s*\(\s*["\']https?://',
    r'document\.location\s*=\s*["\']https?://',
    r'setTimeout\s*\(.*?window\.location',
]

OBFUSC_PATTERNS = [
    (r'eval\s*\(\s*(?:unescape|decodeURIComponent|atob)\s*\(', 35),
    (r'\batob\s*\(\s*["\'][A-Za-z0-9+/=]{30,}["\']', 30),
    (r'String\.fromCharCode\s*\(\s*(?:\d+\s*,\s*){10,}', 30),
    (r'(?:unescape|decodeURIComponent)\s*\(\s*["\'](?:%[0-9A-Fa-f]{2}){10,}', 30),
    (r'var\s+_0x[0-9a-f]{4,}\s*=', 20),
    (r'\\x[0-9a-fA-F]{2}(?:\\x[0-9a-fA-F]{2}){15,}', 20),
    (r'document\.write\s*\(\s*(?:unescape|decodeURIComponent|atob)\s*\(', 25),
    (r'eval\s*\(\s*function\s*\(\s*p\s*,\s*a\s*,\s*c\s*,\s*k', 35),
]

# =========================
# SESSION
# =========================

def _make_session():
    s = requests.Session()
    retry = Retry(
        total=2, backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504]
    )
    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=CRAWL_THREADS + 10,
        pool_maxsize=CRAWL_THREADS + 10,
    )
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s

session = _make_session()

# =========================
# GLOBALS / LOCKS
# =========================

visited          = set()
visited_lock     = Lock()
print_lock       = Lock()
gemini_lock      = Lock()
gemini_key_lock  = Lock()
gemini_calls     = 0
gemini_key_index = 0
gemini_key_status = {k: 0 for k in GEMINI_API_KEYS}

# =========================
# HELPERS
# =========================

def calculate_score(matches, weight):
    return round(math.log1p(matches) * weight * 8)


def is_valid_url(url):
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        path = parsed.path.lower()
        for ext in SKIP_EXTENSIONS:
            if path.endswith(ext):
                return False
        return True
    except:
        return False


def normalize_url(url):
    parsed = urlparse(url)
    clean  = parsed._replace(fragment="", query="")
    return urlunparse(clean).rstrip("/")


def same_domain(url, domain):
    try:
        return urlparse(url).netloc.lower().endswith(domain.lower())
    except:
        return False


def get_severity(score):
    if score >= 80:  return "CRITICAL"
    if score >= 50:  return "HIGH"
    if score >= 25:  return "MEDIUM"
    if score > 0:    return "LOW"
    return "INFO"


def extract_snippet(content, keyword, radius=180):
    m = re.search(re.escape(keyword), content, re.IGNORECASE)
    if m:
        s = max(m.start() - radius, 0)
        e = min(m.end() + radius, len(content))
        return re.sub(r"\s+", " ", content[s:e]).strip()
    return ""


def clean_keyword_slug(kw):
    slug = re.sub(r'[^a-z0-9]+', '-', kw.lower()).strip('-')
    return slug[:50] if slug else ""

# =========================
# UI — BANNER  (Script B style, updated version info)
# =========================

def banner(domain):
    title = Panel(
        Align.center(
            "[bold red]DISCANJATENG FINAL — HYBRID + AI[/bold red]\n"
            "[cyan]Advanced Monitoring Detection Engine Cyber[/cyan]"
        ),
        border_style="red", padding=(1, 4)
    )
    console.print(title)

    gemini_st = (
        f"[green]ACTIVE ({len(GEMINI_API_KEYS)} keys)[/green]"
        if GEMINI_API_KEYS else "[dim]DISABLED[/dim]"
    )
    left = Panel(
        f"[cyan]Target[/cyan]      {domain}\n"
        f"[cyan]Engine[/cyan]      Deep Focus 4-Layer\n"
        f"[cyan]Threads[/cyan]     {THREADS}",
        title="[bold]SYSTEM[/bold]", border_style="cyan"
    )
    right = Panel(
        f"[green]Status[/green]     ACTIVE\n"
        f"[yellow]Started[/yellow]    {datetime.now().strftime('%H:%M:%S')}\n"
        f"[magenta]Gemini[/magenta]     {gemini_st}",
        title="[bold]RUNTIME[/bold]", border_style="green"
    )
    console.print(Columns([left, right], equal=True))


def classify_findings(findings, injection_details=None):
    category_map = {}
    for f in findings:
        cat = f["category"]
        if cat not in category_map:
            category_map[cat] = set()
        category_map[cat].add(f["keyword"])

    if injection_details:
        for inj in injection_details:
            cat = inj.get("category", "injection")
            if cat not in category_map:
                category_map[cat] = set()
            category_map[cat].add(inj["keyword"])

    labels = []
    label_map = {
        "judi":        lambda s: f"JUDI ({s})",
        "porn":        lambda s: f"PORN ({s})",
        "penggugur":   lambda s: f"OBAT ILEGAL ({s})",
        "defacement":  lambda s: "DEFACEMENT (HACKED PAGE)",
        "pharma_spam": lambda s: "PHARMA SPAM",
        "scam":        lambda s: "SCAM / FRAUD",
        "injection":   lambda s: f"SEO INJECTION ({s})",
        "gambling":    lambda s: f"GAMBLING URL ({s})",
        "pornografi":  lambda s: f"PORN URL ({s})",
        "pharma_ilegal": lambda s: f"PHARMA URL ({s})",
    }
    for cat, words in category_map.items():
        sample = ", ".join(list(words)[:2]).upper()
        if cat in label_map:
            labels.append(label_map[cat](sample))
    return labels

# =========================
# MODULE I — URL PATH CLASSIFIER
# =========================

def classify_url_path(url):
    score   = 0
    details = []
    try:
        path         = urlparse(url).path.lower()
        path_decoded = unquote(path)
    except:
        path_decoded = url.lower()

    matched_cats = set()
    for pattern, pts, cat, label in ALL_URL_PATTERNS:
        if re.search(pattern, path_decoded):
            score += pts
            matched_cats.add(cat)
            details.append({
                "type":     "url_slug",
                "category": cat,
                "keyword":  label,
                "pattern":  pattern,
                "matches":  1,
                "weight":   pts / 8,
                "snippet":  path_decoded[:120],
            })

    if len(matched_cats) > 1:
        score += 15

    return min(score, 100), details, list(matched_cats)

# =========================
# MODULE D — HIDDEN CONTENT DETECTOR
# =========================

def detect_hidden_keyword_injection(soup, findings_keywords):
    score, details = 0, []
    if soup is None:
        return score, details

    kws_lower = {kw.lower() for kw in findings_keywords}

    for tag in soup.find_all(True):
        style = tag.get("style", "").lower()
        if not style:
            continue
        is_hidden = any(re.search(p, style) for p in HIDDEN_CSS_PATTERNS)
        if not is_hidden:
            continue
        tag_text = tag.get_text(separator=" ").lower().strip()
        if not tag_text:
            continue
        for kw in kws_lower:
            if kw in tag_text:
                score += 35
                details.append({
                    "type": "hidden_element", "keyword": kw,
                    "tag": tag.name, "style": style[:80],
                    "snippet": tag_text[:100],
                })
                break

    hidden_classes = [
        "hidden", "invisible", "screen-reader",
        "sr-only", "visually-hidden", "off-screen"
    ]
    for tag in soup.find_all(True, class_=True):
        cls = " ".join(tag.get("class", [])).lower()
        if not any(c in cls for c in hidden_classes):
            continue
        tag_text = tag.get_text(separator=" ").lower().strip()
        for kw in kws_lower:
            if kw in tag_text and kw in SEO_INJECTION_BYPASS:
                score += 25
                details.append({
                    "type": "hidden_class", "keyword": kw,
                    "class": cls[:60], "snippet": tag_text[:100],
                })
                break

    return score, details

# =========================
# MODULE E — REDIRECT DETECTOR
# =========================

def detect_redirects(res_history, soup, raw_content, domain):
    score, details = 0, []
    lower = raw_content.lower()

    for r in res_history:
        loc = r.headers.get("Location", "")
        if not loc:
            continue
        try:
            parsed = urlparse(loc)
            if parsed.netloc and domain not in parsed.netloc.lower():
                score += 40
                details.append({
                    "type": "http_redirect",
                    "destination": loc[:100],
                    "status_code": r.status_code,
                })
        except:
            pass

    if soup:
        for meta in soup.find_all("meta"):
            if meta.get("http-equiv", "").lower() != "refresh":
                continue
            content = meta.get("content", "").lower()
            if "url=" not in content:
                continue
            url_part = content.split("url=")[-1].strip().strip("'\"")
            try:
                parsed = urlparse(url_part)
                if parsed.netloc and domain not in parsed.netloc.lower():
                    score += 35
                    details.append({
                        "type": "meta_refresh",
                        "destination": url_part[:100],
                    })
            except:
                pass

    for pattern in JS_REDIRECT_PATTERNS:
        for m in re.findall(pattern, lower):
            url_m = re.search(r'https?://[^\s\'")\]]+', m)
            if url_m:
                dest = url_m.group()
                try:
                    parsed = urlparse(dest)
                    if parsed.netloc and domain not in parsed.netloc.lower():
                        score += 30
                        details.append({
                            "type": "js_redirect",
                            "destination": dest[:100],
                        })
                except:
                    pass

    return score, details

# =========================
# MODULE F — JS OBFUSCATION DETECTOR
# =========================

def detect_js_obfuscation(raw_content):
    score, details = 0, []
    lower = raw_content.lower()
    for pattern, weight in OBFUSC_PATTERNS:
        matches = re.findall(pattern, lower)
        if matches:
            score += weight * len(matches)
            details.append({
                "type": "obfuscation",
                "pattern": pattern[:50],
                "count": len(matches),
            })
    return min(score, 60), details

# =========================
# MODULE G — SEO INJECTION DETECTOR
# =========================

def detect_seo_injection(soup, domain, findings):
    score, details = 0, []
    if soup is None:
        return score, details

    try:
        for a_tag in soup.find_all("a", href=True):
            href      = a_tag.get("href", "").strip()
            link_text = a_tag.get_text(separator=" ").strip().lower()
            if not href or not link_text:
                continue
            try:
                parsed      = urlparse(href)
                is_external = (
                    parsed.netloc
                    and domain not in parsed.netloc.lower()
                    and parsed.scheme in ("http", "https")
                )
            except:
                is_external = False

            if not is_external:
                continue

            for cat, data in KEYWORDS.items():
                for word in data["words"]:
                    if word.lower() in link_text:
                        score += calculate_score(3, data["weight"])
                        details.append({
                            "type":        "external_anchor",
                            "keyword":     word,
                            "category":    cat,
                            "href":        href[:100],
                            "anchor_text": link_text[:80],
                        })
    except:
        pass

    try:
        full_text = soup.get_text(separator=" ").lower()
        for kw in SEO_INJECTION_BYPASS:
            if kw.lower() in full_text:
                already = any(
                    f["keyword"].lower() == kw.lower()
                    for f in findings
                )
                if not already:
                    score += 30
                    details.append({
                        "type": "hidden_bypass_keyword",
                        "keyword": kw, "category": "injection",
                    })
    except:
        pass

    return score, details

# =========================
# MODULE H — DEFACE ANALYZER
# =========================

def advanced_deface_analysis(content):
    score = 0
    lower = content.lower()

    for pattern in DEFACE_PATTERNS_REGEX:
        if re.search(pattern, lower):
            score += 30

    title_m = re.search(r'<title>(.*?)</title>', content, re.I | re.S)
    if title_m:
        t = title_m.group(1).lower()
        for kw in ["hacked", "defaced", "owned", "pwned", "breached"]:
            if kw in t:
                score += 40

    hidden_iframes = re.findall(
        r'<iframe[^>]*style\s*=\s*["\'][^"\']*'
        r'(?:display\s*:\s*none|visibility\s*:\s*hidden|'
        r'width\s*:\s*0|height\s*:\s*0)',
        lower
    )
    if hidden_iframes:
        score += 20

    if re.findall(r'<script[^>]*>[^<]*base64[^<]*</script>', lower):
        score += 15

    return score

# =========================
# LAYER 3 — NEGATION CHECK
# =========================

def negation_penalty(findings, content_lower, injection_details):
    if not findings:
        return 1.0

    bypass_lower    = {k.lower() for k in SEO_INJECTION_BYPASS}
    normal_findings = [f for f in findings if f["keyword"].lower() not in bypass_lower]
    has_bypass      = any(f["keyword"].lower() in bypass_lower for f in findings)
    has_injection   = len(injection_details) > 0

    if not normal_findings:
        return 1.0

    negated_count = 0
    total_matches = sum(f["matches"] for f in normal_findings)

    for f in normal_findings:
        kw = f["keyword"].lower()
        for m in re.finditer(re.escape(kw), content_lower):
            s = max(m.start() - NEGATION_RADIUS, 0)
            e = min(m.end() + NEGATION_RADIUS, len(content_lower))
            window = content_lower[s:e]
            for pat in NEGATION_PATTERNS:
                if re.search(pat, window):
                    negated_count += 1
                    break

    if total_matches == 0:
        return 1.0

    ratio = negated_count / total_matches
    if ratio >= 0.7:   mult = 0.2
    elif ratio >= 0.4: mult = 0.5
    elif ratio > 0:    mult = 0.8
    else:              mult = 1.0

    if has_bypass or has_injection:
        mult = max(mult, 0.5)

    return mult

# =========================
# LAYER 4 — GEMINI AI  (deepfocus.py, round-robin)
# =========================

GEMINI_PROMPT = """Kamu adalah sistem deteksi konten berbahaya untuk website pemerintah Indonesia.

URL: {url}
Kategori terdeteksi: {categories}
Keyword ditemukan: {keywords}
Sinyal tambahan: {extra_signals}
Snippet konten:
---
{snippets}
---

Tentukan apakah halaman ini BENAR-BENAR berisi konten berbahaya atau hanya membahasnya.
Jawab HANYA dengan JSON (tanpa markdown):
{{"verdict":"TRUE_POSITIVE"|"FALSE_POSITIVE"|"UNCERTAIN","reason":"1 kalimat","confidence":0-100}}

- TRUE_POSITIVE: mempromosikan/menyebarkan konten berbahaya atau ada SEO injection
- FALSE_POSITIVE: hanya memberitakan/melarang/memperingatkan
- UNCERTAIN: konteks tidak cukup"""


def _get_gemini_key():
    global gemini_key_index
    now = time.time()
    with gemini_key_lock:
        total = len(GEMINI_API_KEYS)
        for _ in range(total):
            key = GEMINI_API_KEYS[gemini_key_index]
            gemini_key_index = (gemini_key_index + 1) % total
            if gemini_key_status.get(key, 0) <= now:
                return key
    return None


def _mark_cooldown(key, secs=65):
    with gemini_key_lock:
        gemini_key_status[key] = time.time() + secs


def call_gemini(url, findings, snippets_text, extra_signals=""):
    global gemini_calls

    if not GEMINI_API_KEYS:
        return None

    with gemini_lock:
        if gemini_calls >= GEMINI_MAX_CALLS:
            return None
        gemini_calls += 1

    key = _get_gemini_key()
    if not key:
        return None

    categories = list({f["category"] for f in findings})
    keywords   = list({f["keyword"] for f in findings})[:10]

    prompt = GEMINI_PROMPT.format(
        url           = url,
        categories    = ", ".join(categories),
        keywords      = ", ".join(keywords),
        extra_signals = extra_signals or "none",
        snippets      = snippets_text[:1500]
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 200}
    }

    def _post(api_key):
        return requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={api_key}",
            json=payload, timeout=20
        )

    try:
        res = _post(key)
        if res.status_code == 429:
            _mark_cooldown(key)
            alt = _get_gemini_key()
            if alt and alt != key:
                res = _post(alt)
            else:
                return None

        if res.status_code != 200:
            return None

        raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        raw = re.sub(r'^```json\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return json.loads(raw)

    except json.JSONDecodeError:
        return None
    except Exception as e:
        console.print(f"[dim]GEMINI ERROR[/dim] {e}")
        return None


def apply_gemini_verdict(score, vd):
    if not vd:
        return score, None
    v = vd.get("verdict", "UNCERTAIN")
    c = vd.get("confidence", 50)
    if v == "FALSE_POSITIVE" and c >= 70:
        return max(round(score * 0.15), 1), vd
    elif v == "FALSE_POSITIVE" and c >= 50:
        return max(round(score * 0.35), 1), vd
    elif v == "TRUE_POSITIVE" and c >= 70:
        return min(round(score * 1.3), 100), vd
    return score, vd

# =========================
# CONFIDENCE CALCULATOR
# =========================

def calculate_confidence(
    findings, injection_details, hidden_details,
    redirect_details, obfusc_details,
    neg_mult, gemini_verdict,
    url_path_hit, title_hit
):
    conf = 50

    if url_path_hit:         conf += 15
    if title_hit:            conf += 10
    if injection_details:    conf += min(20, len(injection_details) * 7)
    if hidden_details:       conf += min(20, len(hidden_details) * 8)
    if redirect_details:     conf += min(15, len(redirect_details) * 8)
    if obfusc_details:       conf += 10

    categories    = {f["category"] for f in findings}
    if len(categories) > 1: conf += 10

    total_matches = sum(f["matches"] for f in findings)
    if total_matches == 1:    conf -= 10
    elif total_matches >= 5:  conf += 5

    if neg_mult <= 0.2:    conf -= 20
    elif neg_mult <= 0.5:  conf -= 10

    if gemini_verdict:
        v  = gemini_verdict.get("verdict", "UNCERTAIN")
        gm = gemini_verdict.get("confidence", 50)
        if v == "TRUE_POSITIVE":    conf += round(gm * 0.2)
        elif v == "FALSE_POSITIVE": conf -= round(gm * 0.3)

    return max(0, min(100, conf))

# =========================
# MODULE A — SITEMAP PARSER
# =========================

def fetch_sitemap_urls(domain):
    urls      = set()
    urls_lock = Lock()
    visited_sitemaps  = set()
    visited_sm_lock   = Lock()

    sitemap_candidates = [
        f"https://{domain}/wp-sitemap.xml",
        f"https://{domain}/sitemap.xml",
        f"https://{domain}/sitemap_index.xml",
        f"https://{domain}/sitemap-index.xml",
        f"https://{domain}/sitemaps.xml",
        f"http://{domain}/sitemap.xml",
    ]

    try:
        r = session.get(
            f"https://{domain}/robots.txt",
            headers=REQUEST_HEADERS, timeout=8, verify=False
        )
        if r.status_code == 200:
            for line in r.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sm_url = line.split(":", 1)[1].strip()
                    if sm_url and sm_url not in sitemap_candidates:
                        sitemap_candidates.insert(0, sm_url)
    except:
        pass

    def extract_locs_from_xml(content_bytes):
        child_sitemaps, page_urls = [], []
        try:
            soup_xml = BeautifulSoup(content_bytes, "xml")
            sm_tags  = soup_xml.find_all("sitemap") or soup_xml.find_all(re.compile(r'sitemap', re.I))
            url_tags = soup_xml.find_all("url")
            if sm_tags and not url_tags:
                for sm in sm_tags:
                    loc = sm.find("loc")
                    if loc and loc.text.strip():
                        child_sitemaps.append(loc.text.strip())
                if child_sitemaps:
                    return child_sitemaps, page_urls
            for url_tag in url_tags:
                loc = url_tag.find("loc")
                if loc and loc.text.strip():
                    page_urls.append(loc.text.strip())
            if child_sitemaps or page_urls:
                return child_sitemaps, page_urls
        except:
            pass

        try:
            text     = content_bytes.decode("utf-8", errors="replace")
            all_locs = re.findall(r'<loc>\s*(https?://[^<\s]+)\s*</loc>', text)
            has_sitemap_tag = bool(re.search(r'<sitemap[\s>]', text))
            has_url_tag     = bool(re.search(r'<url[\s>]', text))
            if has_sitemap_tag and not has_url_tag:
                child_sitemaps = all_locs
            else:
                page_urls = all_locs
        except:
            pass

        return child_sitemaps, page_urls

    def fetch_one_sitemap(sm_url, depth=0):
        if depth > 5:
            return []
        with visited_sm_lock:
            if sm_url in visited_sitemaps:
                return []
            visited_sitemaps.add(sm_url)
        try:
            r = session.get(sm_url, headers=REQUEST_HEADERS, timeout=12, verify=False)
            if r.status_code != 200:
                return []
            child_sitemaps, page_urls = extract_locs_from_xml(r.content)
            added = 0
            with urls_lock:
                for u in page_urls:
                    if is_valid_url(u) and same_domain(u, domain):
                        urls.add(normalize_url(u))
                        added += 1
            if added:
                console.print(f"    [dim]↳ {sm_url.split('/')[-1]}: +{added} URL[/dim]")
            return child_sitemaps
        except:
            return []

    def fetch_sitemap_tree(root_url):
        queue = [root_url]
        depth = 0
        while queue and depth <= 5:
            next_queue = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                futures = {ex.submit(fetch_one_sitemap, u, depth): u for u in queue}
                for fut in concurrent.futures.as_completed(futures):
                    next_queue.extend(fut.result())
            queue = next_queue
            depth += 1

    console.print("\n[bold yellow]SITEMAP DISCOVERY[/bold yellow]\n")
    found_roots = []
    for sm_url in sitemap_candidates:
        try:
            r = session.head(sm_url, headers=REQUEST_HEADERS, timeout=5, verify=False, allow_redirects=True)
            if r.status_code == 200:
                console.print(f"  [green]✓[/green] {sm_url}")
                found_roots.append(sm_url)
            else:
                console.print(f"  [dim]{r.status_code} {sm_url}[/dim]")
        except:
            console.print(f"  [dim]timeout {sm_url}[/dim]")

    if not found_roots:
        console.print("  [yellow]Tidak ada sitemap, lanjut crawl manual.[/yellow]")
        return urls

    console.print(f"\n  [cyan]Memproses {len(found_roots)} sitemap root(s)...[/cyan]")
    for root in found_roots:
        fetch_sitemap_tree(root)

    console.print(
        f"\n  [green]✓ Sitemap selesai: {len(urls)} URL dari {len(visited_sitemaps)} file[/green]"
    )
    return urls

# =========================
# MODULE B — PARALLEL DEEP CRAWLER
# =========================

def _crawl_worker(url, domain, depth, found_lock, found, queue, stop_event):
    if stop_event.is_set():
        return
    with found_lock:
        if url in found:
            return
        found.add(url)
    if depth > MAX_CRAWL_DEPTH:
        return
    try:
        r = session.get(
            url, headers=REQUEST_HEADERS,
            timeout=CRAWL_TIMEOUT, verify=False, allow_redirects=True, stream=False,
        )
        if "text/html" not in r.headers.get("Content-Type", "").lower():
            return
        body = r.text[:500_000]
        soup = BeautifulSoup(body, "html.parser")
        link_sources = []
        for tag in soup.find_all("a", href=True):
            link_sources.append(tag["href"])
        for tag in soup.find_all("link", href=True):
            if any(x in tag.get("rel", []) for x in ["canonical", "alternate"]):
                link_sources.append(tag["href"])
        new_links = []
        with found_lock:
            for href in link_sources:
                if stop_event.is_set():
                    break
                link = normalize_url(urljoin(url, href))
                if (
                    same_domain(link, domain)
                    and is_valid_url(link)
                    and link not in found
                    and len(found) < MAX_URLS
                ):
                    found.add(link)
                    new_links.append((link, depth + 1))
        for item in new_links:
            queue.append(item)
    except:
        pass


def deep_crawl(start_url, domain):
    found      = set()
    found_lock = Lock()
    stop_event = Event()
    queue      = deque()
    queue.append((normalize_url(start_url), 0))
    found.add(normalize_url(start_url))
    deadline   = time.time() + CRAWL_HARD_LIMIT
    done_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=CRAWL_THREADS) as ex:
        futures = {}
        while True:
            if time.time() > deadline:
                stop_event.set()
                console.print(
                    f"  [yellow]⏱ Hard limit ({CRAWL_HARD_LIMIT}s), "
                    f"dilanjutkan dengan {len(found)} URL[/yellow]"
                )
                break
            with found_lock:
                total_found = len(found)
            if total_found >= MAX_URLS:
                stop_event.set()
                break

            while queue and len(futures) < CRAWL_THREADS * 4:
                url, depth = queue.popleft()
                if depth <= MAX_CRAWL_DEPTH and not stop_event.is_set():
                    f = ex.submit(_crawl_worker, url, domain, depth, found_lock, found, queue, stop_event)
                    futures[f] = url

            if not futures and not queue:
                break

            if futures:
                done_fs, _ = concurrent.futures.wait(
                    list(futures.keys()), timeout=2,
                    return_when=concurrent.futures.FIRST_COMPLETED,
                )
                for f in done_fs:
                    futures.pop(f, None)
                    done_count += 1

            with found_lock:
                cur = len(found)
            elapsed = int(time.time() - (deadline - CRAWL_HARD_LIMIT))
            console.print(
                f"  [dim]crawl: {cur} URL | {len(queue)} antrian | {elapsed}s[/dim]",
                end="\r"
            )

        stop_event.set()
        if futures:
            concurrent.futures.wait(list(futures.keys()), timeout=10)

    console.print()
    return found

# =========================
# MODULE C — DORKING
# =========================

def search_dork(domain, keyword):
    if not SERPER_API_KEY:
        return set()

    results      = set()
    keyword_slug = clean_keyword_slug(keyword)

    for pattern in DORK_PATTERNS:
        if "keyword_slug" in pattern and not keyword_slug:
            continue
        query   = pattern.format(domain=domain, keyword=keyword, keyword_slug=keyword_slug)
        payload = {"q": query, "num": 10, "gl": "id", "hl": "id"}
        headers = {"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"}
        try:
            res = session.post(
                "https://google.serper.dev/search",
                headers=headers, json=payload, timeout=15
            )
            if res.status_code == 200:
                for r in res.json().get("organic", []):
                    link = r.get("link")
                    if link and same_domain(link, domain) and is_valid_url(link):
                        results.add(normalize_url(link))
            elif res.status_code == 429:
                time.sleep(3)
        except:
            pass
        time.sleep(0.8)

    return results

# =========================
# SCANNER
# =========================

def scan_url(url, domain):
    try:
        if not is_valid_url(url):
            return None

        with visited_lock:
            if url in visited:
                return None
            visited.add(url)

        res = session.get(
            url, headers=REQUEST_HEADERS,
            timeout=10, allow_redirects=True, verify=False
        )

        if "text/html" not in res.headers.get("Content-Type", "").lower():
            return None

        raw_content = html.unescape(res.text)
        if len(raw_content) < 50:
            return None

        soup          = BeautifulSoup(raw_content, "html.parser")
        title_tag     = soup.find("title")
        title_text    = title_tag.get_text() if title_tag else ""
        full_combined = raw_content.lower() + " " + title_text.lower()
        url_lower     = url.lower()

        # ── MODULE I: URL Path Classifier — jalan PERTAMA ──
        url_path_score, url_path_details, url_path_cats = classify_url_path(url)

        # ── Keyword scanning ──
        findings = []
        for category, data in KEYWORDS.items():
            weight = data["weight"]
            for word in data["words"]:
                word_lower = word.lower()
                count = len(re.findall(re.escape(word_lower), full_combined))
                if count > 0:
                    findings.append({
                        "category": category,
                        "keyword":  word,
                        "matches":  count,
                        "weight":   weight,
                        "source":   "content",
                        "snippet":  extract_snippet(full_combined, word_lower),
                    })

        all_findings  = findings + url_path_details
        findings_kw   = [f["keyword"] for f in all_findings]

        hidden_score,   hidden_details   = detect_hidden_keyword_injection(soup, findings_kw)
        redirect_score, redirect_details = detect_redirects(res.history, soup, raw_content, domain)
        obfusc_score,   obfusc_details   = detect_js_obfuscation(raw_content)
        inject_score,   inject_details   = detect_seo_injection(soup, domain, all_findings)

        kw_score = sum(calculate_score(f["matches"], f["weight"]) for f in findings)
        extra    = (
            detect_deface_pattern(raw_content)
            + advanced_deface_analysis(raw_content)
            + detect_hidden_content(raw_content)
            + detect_external_links(raw_content, domain)
        )

        # ── Base score formula (TIDAK DIUBAH dari deepfocus.py) ──
        base_score = (
            kw_score + extra
            + hidden_score + redirect_score + obfusc_score + inject_score
            + url_path_score
        )

        if base_score == 0:
            return None

        # ── L1: URL path bonus dari keyword KEYWORDS ──
        l1 = 0
        try:
            path = urlparse(url_lower).path
        except:
            path = url_lower
        for f in findings:
            kw   = f["keyword"].lower()
            slug = re.sub(r'[^a-z0-9]', '-', kw)
            if kw in path or slug in path:
                l1 += calculate_score(2, f["weight"])
        url_path_hit = url_path_score > 0 or l1 > 0

        # ── L2: Title bonus ──
        l2  = 0
        tl  = title_text.lower()
        for f in all_findings:
            if f["keyword"].lower() in tl:
                l2 += calculate_score(1, f.get("weight", 1))
        title_hit = l2 > 0

        # ── L3: Negation ──
        neg = negation_penalty(findings, full_combined, inject_details)

        score_v3 = round((base_score + l1 + l2) * neg)
        score_v3 = min(score_v3, 100)

        # ── L4: Gemini AI ──
        gemini_verdict = None
        if GEMINI_API_KEYS and GEMINI_SCORE_MIN <= score_v3 <= GEMINI_SCORE_MAX:
            snippets_text = "\n\n".join(
                f"[{f['category']}] {f['keyword']} (x{f['matches']}):\n"
                f"{f.get('snippet', '')}"
                for f in all_findings[:8]
            )
            extra_parts = []
            if url_path_cats:    extra_parts.append(f"URL slug: {', '.join(url_path_cats)}")
            if inject_details:   extra_parts.append(f"SEO injection: {len(inject_details)} anchor")
            if hidden_details:   extra_parts.append(f"Hidden: {len(hidden_details)} elemen")
            if redirect_details: extra_parts.append(f"Redirect: {len(redirect_details)}")
            if obfusc_details:   extra_parts.append(f"Obfusc: {len(obfusc_details)}")

            gemini_result = call_gemini(url, all_findings, snippets_text, "; ".join(extra_parts))
            if gemini_result:
                score_v3, gemini_verdict = apply_gemini_verdict(score_v3, gemini_result)
                score_v3 = min(score_v3, 100)

        final_score = max(score_v3, 0)
        if final_score < MIN_SCORE_REPORT:
            return None

        # URL negation guard — berita pemerintah
        import re as _re
        _url_neg = _re.compile(
            r'(lawan|berantas|larang|cegah|waspada|sidak|anti|sanksi|'
            r'korban|bahaya|literasi|dilarang|dicoret|tindak)', _re.I)
        if _url_neg.search(url) and final_score < 70:
            final_score = round(final_score * 0.3)
            if final_score < MIN_SCORE_REPORT:
                return None

        confidence = calculate_confidence(
            all_findings, inject_details, hidden_details,
            redirect_details, obfusc_details,
            neg, gemini_verdict, url_path_hit, title_hit
        )

        severity = get_severity(final_score)
        labels   = classify_findings(all_findings, inject_details)

        parts = []
        if url_path_score > 0: parts.append(f"URL+{url_path_score}")
        if l1 > 0:             parts.append(f"L1+{l1}")
        if l2 > 0:             parts.append(f"L2+{l2}")
        if neg < 1.0:          parts.append(f"L3×{neg}")
        if inject_score > 0:   parts.append(f"INJ+{inject_score}")
        if hidden_score > 0:   parts.append(f"HID+{hidden_score}")
        if redirect_score > 0: parts.append(f"RDR+{redirect_score}")
        if obfusc_score > 0:   parts.append(f"OBF+{obfusc_score}")
        if gemini_verdict:
            v = gemini_verdict.get("verdict", "?")
            c = gemini_verdict.get("confidence", 0)
            parts.append(f"AI:{v[:2]}({c}%)")
        layer_str = " ".join(parts) if parts else "no adjust"

        color = {
            "CRITICAL": "red", "HIGH": "bright_red",
            "MEDIUM": "yellow", "LOW": "green", "INFO": "cyan"
        }[severity]

        with print_lock:
            console.print(f"[bold bright_white]SCAN[/bold bright_white] [dim]{url}[/dim]")
            for label in labels:
                console.print(f"   [cyan]→ {label}[/cyan]")
            if inject_details:
                console.print(
                    f"   [magenta]→ SEO INJECTION: "
                    f"{len(inject_details)} external anchor[/magenta]"
                )
            console.print(
                f"   [{color}]{severity:<8}[/{color}] "
                f"score={final_score} conf={confidence}%  "
                f"[dim]{layer_str}[/dim]\n"
            )

        return {
            "url":               url,
            "score":             final_score,
            "base_score":        base_score,
            "confidence":        confidence,
            "severity":          severity,
            "hash":              content_hash(raw_content),
            "findings":          all_findings,
            "injection_details": inject_details,
            "hidden_details":    hidden_details,
            "redirect_details":  redirect_details,
            "obfusc_details":    obfusc_details,
            "url_path_details":  url_path_details,
            "layer_info":        layer_str,
            "gemini_verdict":    gemini_verdict,
        }

    except Exception as e:
        console.print(f"[red]SCAN ERROR[/red] {url} → {e}")
        return None

# =========================
# REPORT TXT
# =========================

def save_txt_report(results, domain):
    filename  = f"result_deepfocus_{domain}.txt"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sev_order = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]

    with open(filename, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write(f"  DISCANJATENG FINAL — Report\n")
        f.write(f"  Domain  : {domain}\n")
        f.write(f"  Scanned : {timestamp}\n")
        f.write(f"  Total   : {len(results)} URL\n")
        f.write("=" * 80 + "\n\n")

        grouped = {}
        for r in results:
            grouped.setdefault(r["severity"], []).append(r)

        for sev in sev_order:
            if sev not in grouped:
                continue
            items = grouped[sev]
            f.write(f"{'─'*80}\n  [{sev}]  ({len(items)} URL)\n{'─'*80}\n")
            for idx, r in enumerate(items, 1):
                cats = list({fn["category"] for fn in r["findings"]})
                gv   = r.get("gemini_verdict")
                gvs  = ""
                if gv:
                    gvs = (
                        f" | AI:{gv.get('verdict','?')} "
                        f"({gv.get('confidence',0)}%) "
                        f"— {gv.get('reason','')}"
                    )
                f.write(
                    f"\n  [{idx:>3}] Score:{r['score']} "
                    f"Conf:{r['confidence']}%"
                    f"(base={r.get('base_score',r['score'])})"
                    f"{gvs}\n"
                )
                f.write(f"        URL   : {r['url']}\n")
                f.write(f"        Type  : {', '.join(cats).upper()}\n")
                f.write(f"        Layer : {r.get('layer_info','-')}\n")
                for fn in r["findings"][:5]:
                    f.write(
                        f"        KW    : [{fn['category']}] "
                        f"{fn['keyword']} (x{fn['matches']})\n"
                    )
                    snip = fn.get("snippet", "")[:120]
                    if snip:
                        f.write(f"        CTX   : ...{snip}...\n")
                for inj in r.get("injection_details", [])[:3]:
                    f.write(
                        f"        INJ   : [{inj['type']}] "
                        f"'{inj['keyword']}'"
                        f"{' → '+inj.get('href','')[:60] if 'href' in inj else ''}\n"
                    )
                for hid in r.get("hidden_details", [])[:3]:
                    f.write(
                        f"        HID   : [{hid['tag']}] "
                        f"'{hid['keyword']}' — {hid['snippet'][:60]}\n"
                    )
                for rdr in r.get("redirect_details", [])[:2]:
                    f.write(
                        f"        RDR   : [{rdr['type']}] "
                        f"→ {rdr.get('destination','')[:60]}\n"
                    )
                for up in r.get("url_path_details", [])[:5]:
                    f.write(
                        f"        URL   : [{up['category']}] "
                        f"slug={up['keyword']} (+{int(up['weight']*8)}pt)\n"
                    )
            f.write("\n")

        f.write("=" * 80 + "\n  URL INDEX\n" + "=" * 80 + "\n")
        for idx, r in enumerate(results, 1):
            flags = []
            if r.get("url_path_details"):  flags.append("URL")
            if r.get("injection_details"): flags.append("INJ")
            if r.get("hidden_details"):    flags.append("HID")
            if r.get("redirect_details"):  flags.append("RDR")
            if r.get("obfusc_details"):    flags.append("OBF")
            fs = f" [{','.join(flags)}]" if flags else ""
            f.write(
                f"{idx:>4}. [{r['score']:>3}|C{r['confidence']:>3}%]"
                f" [{r['severity']:<8}]{fs}  {r['url']}\n"
            )

    return filename

# =========================
# TABEL HASIL  (Script B style — kolom Conf + Flags dari deepfocus)
# =========================

def print_results_table(results):
    console.print()
    table = Table(
        title="[bold]Detection Summary[/bold]",
        box=box.SIMPLE_HEAVY,
        expand=True, show_lines=False,
        header_style="bold cyan",
    )
    table.add_column("No",    justify="right", no_wrap=True, width=4)
    table.add_column("URL",   no_wrap=True, ratio=6, overflow="ellipsis")
    table.add_column("Score", justify="center", no_wrap=True, width=6)
    table.add_column("Conf",  justify="center", no_wrap=True, width=5)
    table.add_column("Sev",   justify="center", no_wrap=True, width=9)
    table.add_column("Flags", justify="center", no_wrap=True, width=18)

    severity_style = {
        "CRITICAL": "bold red", "HIGH": "bright_red",
        "MEDIUM": "yellow",     "LOW": "green", "INFO": "cyan",
    }

    for idx, r in enumerate(results, 1):
        sev   = r["severity"]
        style = severity_style.get(sev, "white")
        conf  = r["confidence"]
        conf_str = (
            f"[green]{conf}[/green]" if conf >= 70
            else f"[yellow]{conf}[/yellow]" if conf >= 40
            else f"[dim]{conf}[/dim]"
        )
        flags = []
        if r.get("url_path_details"):  flags.append(f"[cyan]URL{len(r['url_path_details'])}[/cyan]")
        if r.get("injection_details"): flags.append(f"[magenta]INJ{len(r['injection_details'])}[/magenta]")
        if r.get("hidden_details"):    flags.append(f"[red]HID{len(r['hidden_details'])}[/red]")
        if r.get("redirect_details"):  flags.append(f"[yellow]RDR[/yellow]")
        if r.get("obfusc_details"):    flags.append(f"[yellow]OBF[/yellow]")
        gv = r.get("gemini_verdict")
        if gv:
            flags.append({
                "TRUE_POSITIVE":  "[red]AI:TP[/red]",
                "FALSE_POSITIVE": "[green]AI:FP[/green]",
                "UNCERTAIN":      "[yellow]AI:?[/yellow]",
            }.get(gv.get("verdict", ""), ""))
        flags_str = " ".join(flags) if flags else "[dim]—[/dim]"

        table.add_row(
            str(idx), r["url"],
            str(r["score"]), conf_str,
            f"[{style}]{sev}[/{style}]",
            flags_str,
        )

    console.print(table)

# =========================
# RINGKASAN PANEL
# =========================

def print_summary_panel(results, domain, txt_file):
    sev_order  = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    sev_counts = {}
    for r in results:
        sev_counts[r["severity"]] = sev_counts.get(r["severity"], 0) + 1

    severity_style = {
        "CRITICAL": "bold red", "HIGH": "bright_red",
        "MEDIUM": "yellow",     "LOW": "green", "INFO": "cyan",
    }
    sev_lines = "  ".join(
        f"[{severity_style.get(s,'white')}]{s}:{sev_counts[s]}"
        f"[/{severity_style.get(s,'white')}]"
        for s in sev_order if s in sev_counts
    )

    total_url = sum(1 for r in results if r.get("url_path_details"))
    total_inj = sum(1 for r in results if r.get("injection_details"))
    total_hid = sum(1 for r in results if r.get("hidden_details"))
    total_rdr = sum(1 for r in results if r.get("redirect_details"))
    total_obf = sum(1 for r in results if r.get("obfusc_details"))
    g_tp = sum(
        1 for r in results if r.get("gemini_verdict")
        and r["gemini_verdict"].get("verdict") == "TRUE_POSITIVE"
    )
    g_fp = sum(
        1 for r in results if r.get("gemini_verdict")
        and r["gemini_verdict"].get("verdict") == "FALSE_POSITIVE"
    )

    extra = ""
    if total_url: extra += f"\n[cyan]URL Slug Match[/cyan]    : {total_url} URL"
    if total_inj: extra += f"\n[magenta]SEO Injection[/magenta]    : {total_inj} URL"
    if total_hid: extra += f"\n[red]Hidden Injection[/red] : {total_hid} URL"
    if total_rdr: extra += f"\n[yellow]Redirect[/yellow]         : {total_rdr} URL"
    if total_obf: extra += f"\n[yellow]JS Obfuscation[/yellow]   : {total_obf} URL"
    if GEMINI_API_KEYS:
        extra += f"\n[cyan]Gemini calls[/cyan]     : {gemini_calls} (TP={g_tp}, FP={g_fp})"

    console.print(
        Panel(
            f"[white]Total URL terdeteksi[/white] : [bold]{len(results)}[/bold]\n"
            f"[white]Breakdown[/white]            : {sev_lines}"
            f"{extra}\n"
            f"[green]TXT[/green]                  : {txt_file}\n"
            f"[green]JSON[/green]                 : result_deepfocus_{domain}.json\n"
            f"[dim]Selesai[/dim]              : {datetime.now()}",
            title="[bold green]SCAN COMPLETE[/bold green]",
            border_style="green"
        )
    )

# =========================
# TELEGRAM NOTIFIER  (Script B feature)
# =========================

def send_telegram_alerts(results, domain):
    if not _TELEGRAM_AVAILABLE or not BOT_TOKEN or not CHAT_ID:
        console.print("[dim]Telegram: skip (BOT_TOKEN/CHAT_ID tidak diset)[/dim]")
        return

    console.print("\n[bold yellow]SENDING TELEGRAM ALERTS[/bold yellow]\n")
    notif = TelegramNotifier(BOT_TOKEN, CHAT_ID)
    for r in results:
        keywords = list({f["keyword"] for f in r.get("findings", [])})
        notif.send_alert(
            url=r["url"], score=r["score"],
            baseline="CHANGED", keywords=keywords, domain=domain
        )
    notif.send_summary(domain, results)

# =========================
# RUN SCAN  (callable dari Flask)
# =========================

def run_scan(domain: str, progress_callback=None) -> list:
    """
    Entry point untuk dipakai dari Flask maupun CLI.
    progress_callback(pct, msg) dipanggil tiap fase jika disediakan.
    Return: list of result dicts.
    """
    global visited, gemini_calls, gemini_key_index

    # Reset state tiap scan baru
    visited          = set()
    gemini_calls     = 0
    gemini_key_index = 0

    all_urls = set()
    all_urls.add(normalize_url(f"https://{domain}"))
    all_urls.add(normalize_url(f"http://{domain}"))

    def _progress(pct, msg):
        if progress_callback:
            progress_callback(pct, msg)

    # ── A: Sitemap ──
    _progress(5, "Sitemap discovery...")
    sitemap_urls = fetch_sitemap_urls(domain)
    all_urls.update(sitemap_urls)

    # ── B: Dorking ──
    _progress(15, "Dorking...")
    console.print("\n[bold yellow]DORKING INTELLIGENCE[/bold yellow]\n")
    total_kw = sum(len(KEYWORDS[c]["words"]) for c in KEYWORDS)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        task = progress.add_task("Collecting search footprints", total=total_kw)
        for category in KEYWORDS:
            for word in KEYWORDS[category]["words"]:
                all_urls.update(search_dork(domain, word))
                progress.update(task, advance=1)

    # ── C: Deep Crawl ──
    _progress(35, "Deep crawling...")
    console.print("\n[bold yellow]DEEP DOMAIN CRAWLING[/bold yellow]\n")
    console.print(
        f"  [dim]depth={MAX_CRAWL_DEPTH} | max_urls={MAX_URLS} | "
        f"threads={CRAWL_THREADS} | hard_limit={CRAWL_HARD_LIMIT}s[/dim]\n"
    )
    for root in [f"https://{domain}", f"http://{domain}"]:
        console.print(f"[cyan]SEED[/cyan] {root}")
        all_urls.update(deep_crawl(root, domain))

    console.print(f"\n[green]Total URL terindeks: {len(all_urls)}[/green]")

    if not all_urls:
        console.print("[red]Tidak ada URL[/red]")
        return []

    # ── D: Scanning ──
    _progress(55, f"Scanning {len(all_urls)} URL...")
    console.print("\n[bold yellow]CONTENT INSPECTION[/bold yellow]\n")
    if GEMINI_API_KEYS:
        console.print(
            f"[cyan]Gemini AI aktif[/cyan] — "
            f"{len(GEMINI_API_KEYS)} key, zona {GEMINI_SCORE_MIN}–{GEMINI_SCORE_MAX}, "
            f"max {GEMINI_MAX_CALLS} panggilan\n"
        )

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as ex:
        futures = [ex.submit(scan_url, url, domain) for url in all_urls]
        for fut in concurrent.futures.as_completed(futures):
            r = fut.result()
            if r:
                results.append(r)

    results.sort(key=lambda x: (-x["score"], x["url"]))
    _progress(100, "Selesai")
    return results

# =========================
# MAIN  (CLI entry point)
# =========================

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 discanjateng_final.py domain.com")
        sys.exit(1)

    domain = sys.argv[1]
    banner(domain)

    results  = run_scan(domain)
    txt_file = save_txt_report(results, domain)
    save_json_report(results, f"deepfocus_{domain}")

    print_results_table(results)
    print_summary_panel(results, domain, txt_file)
    send_telegram_alerts(results, domain)


if __name__ == "__main__":
    main()
