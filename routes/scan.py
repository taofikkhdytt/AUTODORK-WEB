"""
routes/scan.py
==============
Flask routes: TIDAK DIUBAH dari AUTODORK-WEB.
Engine scan (run_scan): diganti dengan deepfocus.py (Script A).

Yang diganti  : fungsi run_scan() dan semua helper internalnya
Yang TIDAK diubah : semua @scan.route, DB, PDF export, Sheets, Telegram
"""

from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, flash
from flask_login import login_required, current_user
from app import socketio, db
import json
from models import ScanHistory
from datetime import datetime
import threading
import os

scan = Blueprint('scan', __name__)
active_scans = {}


# =============================================================================
# ENGINE DEEPFOCUS — semua kode di bawah ini dari Script A (deepfocus.py)
# Tidak ada yang disederhanakan.
# =============================================================================

import requests as _req
import re
import html
import math
import time
import json as _json
import concurrent.futures
import urllib3

from collections import deque
from urllib.parse import urljoin, urlparse, urlunparse, unquote
from bs4 import BeautifulSoup
from threading import Lock, Event
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from keywords import KEYWORDS
from pattern_detector import detect_deface_pattern
from hidden_detector import detect_hidden_content
from external_link_checker import detect_external_links
from baseline_compare import content_hash
from report_exporter import save_json_report

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ── CONFIG (dari deepfocus.py) ────────────────────────────────────────────────

from dotenv import load_dotenv
load_dotenv()
_SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")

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
MIN_SCORE_REPORT = 40

_REQUEST_HEADERS = {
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

# ── NEGATION PATTERNS (Layer 3) ───────────────────────────────────────────────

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

URL_NEGATION_PATTERNS = [
    r'berantas.judi',       r'larang.judi',         r'anti.judi',
    r'cegah.judi',          r'tindak.judi',          r'sidak.judi',
    r'bahaya.judi',         r'korban.judi',           r'pemberantasan.judi',
    r'dampak.judi',         r'larangan.judi',         r'waspada.judi',
    r'kecandungan.judi',    r'terindikasi.judi',      r'judi.online.dilarang',
    r'berantas.togel',      r'larang.togel',          r'tidak.ada.togel',
    r'isu.hoaks',           r'hoaks',                 r'disinformasi',
    r'anti.pornografi',     r'bahaya.pornografi',
    r'konten.dewasa.beredar', r'komik.konten.dewasa',
    r'pola.asuh',           r'pembinaan',
    r'waspada.pinjol',      r'lawan.pinjol',
    r'hoaks.give.away',     r'hoaks.giveaway',
    r'lhkpn',               r'pakta.integritas',
    r'perjanjian.kinerja',
]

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

# ── URL PATH PATTERNS ─────────────────────────────────────────────────────────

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

DEFACE_PATTERNS_REGEX = [
    r"hacked\s+by",    r"defaced\s+by",
    r"owned\s+by",     r"pwned\s+by",
    r"we\s+are\s+anonymous", r"greetz\s+to",
    r"r00t3d\s+by",    r"this\s+site\s+has\s+been\s+hacked",
    r"h4ck3d\s+by",
]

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


# ── SESSION ───────────────────────────────────────────────────────────────────

def _make_session():
    s = _req.Session()
    retry = Retry(
        total=1, backoff_factor=0.1,
        status_forcelist=[429, 502, 503, 504]
    )
    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=CRAWL_THREADS + 10,
        pool_maxsize=CRAWL_THREADS + 10,
    )
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    return s

_session = _make_session()


# ── HELPERS ───────────────────────────────────────────────────────────────────

def _calculate_score(matches, weight):
    return round(math.log1p(matches) * weight * 8)

def _is_valid_url(url):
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

def _normalize_url(url):
    parsed = urlparse(url)
    clean  = parsed._replace(fragment="", query="")
    return urlunparse(clean).rstrip("/")

def _same_domain(url, domain):
    try:
        return urlparse(url).netloc.lower().endswith(domain.lower())
    except:
        return False

def _get_severity(score):
    if score >= 80:  return "CRITICAL"
    if score >= 50:  return "HIGH"
    if score >= 25:  return "MEDIUM"
    if score > 0:    return "LOW"
    return "INFO"

def _extract_snippet(content, keyword, radius=180):
    m = re.search(re.escape(keyword), content, re.IGNORECASE)
    if m:
        s = max(m.start() - radius, 0)
        e = min(m.end() + radius, len(content))
        return re.sub(r"\s+", " ", content[s:e]).strip()
    return ""

def _clean_keyword_slug(kw):
    slug = re.sub(r'[^a-z0-9]+', '-', kw.lower()).strip('-')
    return slug[:50] if slug else ""


# ── MODULE I: URL PATH CLASSIFIER ────────────────────────────────────────────

def classify_url_path(url):
    score, details = 0, []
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


# ── MODULE D: HIDDEN CONTENT DETECTOR ────────────────────────────────────────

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

    hidden_classes = ["hidden", "invisible", "screen-reader",
                      "sr-only", "visually-hidden", "off-screen"]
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


# ── MODULE E: REDIRECT DETECTOR ──────────────────────────────────────────────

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
                details.append({"type": "http_redirect",
                                 "destination": loc[:100],
                                 "status_code": r.status_code})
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
                    details.append({"type": "meta_refresh",
                                    "destination": url_part[:100]})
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
                        details.append({"type": "js_redirect",
                                        "destination": dest[:100]})
                except:
                    pass

    return score, details


# ── MODULE F: JS OBFUSCATION DETECTOR ────────────────────────────────────────

def detect_js_obfuscation(raw_content):
    score, details = 0, []
    lower = raw_content.lower()
    for pattern, weight in OBFUSC_PATTERNS:
        matches = re.findall(pattern, lower)
        if matches:
            score += weight * len(matches)
            details.append({"type": "obfuscation",
                             "pattern": pattern[:50],
                             "count": len(matches)})
    return min(score, 60), details


# ── MODULE G: SEO INJECTION DETECTOR ─────────────────────────────────────────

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
                        score += _calculate_score(3, data["weight"])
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
                already = any(f["keyword"].lower() == kw.lower() for f in findings)
                if not already:
                    score += 30
                    details.append({"type": "hidden_bypass_keyword",
                                    "keyword": kw, "category": "injection"})
    except:
        pass

    return score, details


# ── MODULE H: DEFACE ANALYZER ────────────────────────────────────────────────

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


# ── LAYER 3: NEGATION ────────────────────────────────────────────────────────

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


# ── LAYER 4: GEMINI AI (round-robin + cooldown) ───────────────────────────────

_gemini_lock      = Lock()
_gemini_key_lock  = Lock()
_gemini_calls     = 0
_gemini_key_index = 0
_gemini_key_status = {k: 0 for k in GEMINI_API_KEYS}


def _get_gemini_key():
    global _gemini_key_index
    now = time.time()
    with _gemini_key_lock:
        total = len(GEMINI_API_KEYS)
        for _ in range(total):
            key = GEMINI_API_KEYS[_gemini_key_index]
            _gemini_key_index = (_gemini_key_index + 1) % total
            if _gemini_key_status.get(key, 0) <= now:
                return key
    return None


def _mark_cooldown(key, secs=65):
    with _gemini_key_lock:
        _gemini_key_status[key] = time.time() + secs


def call_gemini(url, findings, snippets_text, extra_signals=""):
    global _gemini_calls

    if not GEMINI_API_KEYS:
        return None

    with _gemini_lock:
        if _gemini_calls >= GEMINI_MAX_CALLS:
            return None
        _gemini_calls += 1

    key = _get_gemini_key()
    if not key:
        return None

    categories = list({f["category"] for f in findings})
    keywords   = list({f["keyword"]  for f in findings})[:10]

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
        return _req.post(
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
        return _json.loads(raw)
    except _json.JSONDecodeError:
        return None
    except Exception as e:
        print(f"[GEMINI ERROR] {e}")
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


# ── CONFIDENCE CALCULATOR ────────────────────────────────────────────────────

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

    categories = {f["category"] for f in findings}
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


# ── DORKING ───────────────────────────────────────────────────────────────────

def _search_dork(domain, keyword, serper_key):
    if not serper_key:
        return set()
    results      = set()
    keyword_slug = _clean_keyword_slug(keyword)
    headers      = {"X-API-KEY": serper_key, "Content-Type": "application/json"}

    for pattern in DORK_PATTERNS:
        if "keyword_slug" in pattern and not keyword_slug:
            continue
        query   = pattern.format(domain=domain, keyword=keyword, keyword_slug=keyword_slug)
        payload = {"q": query, "num": 10, "gl": "id", "hl": "id"}
        try:
            res = _session.post(
                "https://google.serper.dev/search",
                headers=headers, json=payload, timeout=15
            )
            if res.status_code == 200:
                for r in res.json().get("organic", []):
                    link = r.get("link")
                    if link and _same_domain(link, domain) and _is_valid_url(link):
                        results.add(_normalize_url(link))
            elif res.status_code == 429:
                time.sleep(3)
        except:
            pass
        time.sleep(0.8)

    return results


# ── DEEP CRAWLER ──────────────────────────────────────────────────────────────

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
        r = _session.get(
            url, headers=_REQUEST_HEADERS,
            timeout=CRAWL_TIMEOUT, verify=False,
            allow_redirects=True, stream=False
        )
        if "text/html" not in r.headers.get("Content-Type", "").lower():
            return
        body = r.text[:500_000]
        soup = BeautifulSoup(body, "html.parser")
        new_links = []
        with found_lock:
            for tag in soup.find_all("a", href=True):
                if stop_event.is_set():
                    break
                link = _normalize_url(urljoin(url, tag["href"]))
                if (
                    _same_domain(link, domain)
                    and _is_valid_url(link)
                    and link not in found
                    and len(found) < MAX_URLS
                ):
                    found.add(link)
                    new_links.append((link, depth + 1))
        for item in new_links:
            queue.append(item)
    except:
        pass


def _deep_crawl(start_url, domain):
    found      = set()
    found_lock = Lock()
    stop_event = Event()
    queue      = deque()
    queue.append((_normalize_url(start_url), 0))
    found.add(_normalize_url(start_url))
    deadline   = time.time() + CRAWL_HARD_LIMIT

    with concurrent.futures.ThreadPoolExecutor(max_workers=CRAWL_THREADS) as ex:
        futures = {}
        while True:
            if time.time() > deadline:
                stop_event.set()
                print(f"[CRAWL] Hard limit {CRAWL_HARD_LIMIT}s, {len(found)} URL")
                break
            if len(found) >= MAX_URLS:
                stop_event.set()
                break

            while queue and len(futures) < CRAWL_THREADS * 4:
                url, depth = queue.popleft()
                if depth <= MAX_CRAWL_DEPTH and not stop_event.is_set():
                    f = ex.submit(_crawl_worker, url, domain, depth,
                                  found_lock, found, queue, stop_event)
                    futures[f] = url

            if not futures and not queue:
                break

            if futures:
                done_fs, _ = concurrent.futures.wait(
                    list(futures.keys()), timeout=2,
                    return_when=concurrent.futures.FIRST_COMPLETED
                )
                for f in done_fs:
                    futures.pop(f, None)

        stop_event.set()
        if futures:
            concurrent.futures.wait(list(futures.keys()), timeout=10)

    return found


# ── SCAN URL (deepfocus engine + socketio emit) ───────────────────────────────

def _scan_url(url, domain, scan_id, visited, visited_lock):
    try:
        if not _is_valid_url(url):
            return None

        with visited_lock:
            if url in visited:
                return None
            visited.add(url)

        # Emit progress ke browser (Script B feature)
        socketio.emit('scan_progress', {
            'scan_id': scan_id,
            'message': f'Scanning: {url[:80]}...'
        })

        res = _session.get(
            url, headers=_REQUEST_HEADERS,
            timeout=10, allow_redirects=True, verify=False
        )

        if "text/html" not in res.headers.get("Content-Type", "").lower():
            return None

        raw_content   = html.unescape(res.text)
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
                        "snippet":  _extract_snippet(full_combined, word_lower),
                    })

        all_findings = findings + url_path_details
        findings_kw  = [f["keyword"] for f in all_findings]

        hidden_score,   hidden_details   = detect_hidden_keyword_injection(soup, findings_kw)
        redirect_score, redirect_details = detect_redirects(res.history, soup, raw_content, domain)
        obfusc_score,   obfusc_details   = detect_js_obfuscation(raw_content)
        inject_score,   inject_details   = detect_seo_injection(soup, domain, all_findings)

        kw_score = sum(_calculate_score(f["matches"], f["weight"]) for f in findings)
        extra    = (
            detect_deface_pattern(raw_content)
            + advanced_deface_analysis(raw_content)
            + detect_hidden_content(raw_content)
            + detect_external_links(raw_content, domain)
        )

        # ── Base score (formula deepfocus — TIDAK DIUBAH) ──
        base_score = (
            kw_score + extra
            + hidden_score + redirect_score + obfusc_score + inject_score
            + url_path_score
        )

        if base_score == 0:
            return None

        # ── L1: URL path bonus dari KEYWORDS ──
        l1 = 0
        try:
            path = urlparse(url_lower).path
        except:
            path = url_lower
        for f in findings:
            kw   = f["keyword"].lower()
            slug = re.sub(r'[^a-z0-9]', '-', kw)
            if kw in path or slug in path:
                l1 += _calculate_score(2, f["weight"])
        url_path_hit = url_path_score > 0 or l1 > 0

        # ── L2: Title bonus ──
        l2 = 0
        tl = title_text.lower()
        for f in all_findings:
            if f["keyword"].lower() in tl:
                l2 += _calculate_score(1, f.get("weight", 1))
        title_hit = l2 > 0

        # ── L3: Negation ──
        neg = negation_penalty(findings, full_combined, inject_details)

        # URL-based negation: kalau URL sendiri adalah berita/editorial
        url_is_editorial = any(re.search(p, url_lower) for p in URL_NEGATION_PATTERNS)
        if url_is_editorial and not inject_details and not hidden_details and not url_path_details:
            neg = min(neg, 0.2)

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
            if inject_details:   extra_parts.append(f"SEO injection: {len(inject_details)}")
            if hidden_details:   extra_parts.append(f"Hidden: {len(hidden_details)}")
            if redirect_details: extra_parts.append(f"Redirect: {len(redirect_details)}")
            if obfusc_details:   extra_parts.append(f"Obfusc: {len(obfusc_details)}")

            gemini_result = call_gemini(
                url, all_findings, snippets_text, "; ".join(extra_parts)
            )
            if gemini_result:
                score_v3, gemini_verdict = apply_gemini_verdict(score_v3, gemini_result)
                score_v3 = min(score_v3, 100)

        final_score = max(score_v3, 0)
        if final_score < MIN_SCORE_REPORT:
            return None

        confidence = calculate_confidence(
            all_findings, inject_details, hidden_details,
            redirect_details, obfusc_details,
            neg, gemini_verdict, url_path_hit, title_hit
        )

        severity = _get_severity(final_score)

        parts = []
        if url_path_score > 0: parts.append(f"URL+{url_path_score}")
        if l1 > 0:             parts.append(f"L1+{l1}")
        if l2 > 0:             parts.append(f"L2+{l2}")
        if neg < 1.0:          parts.append(f"L3x{neg}")
        if inject_score > 0:   parts.append(f"INJ+{inject_score}")
        if hidden_score > 0:   parts.append(f"HID+{hidden_score}")
        if redirect_score > 0: parts.append(f"RDR+{redirect_score}")
        if obfusc_score > 0:   parts.append(f"OBF+{obfusc_score}")
        if gemini_verdict:
            v = gemini_verdict.get("verdict", "?")
            c = gemini_verdict.get("confidence", 0)
            parts.append(f"AI:{v[:2]}({c}%)")
        layer_str = " ".join(parts) if parts else "no_adjust"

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
        err = str(e)
        if any(x in err for x in ["Connection reset","Connection aborted","Name or service not known","too many 500"]):
            return None  # silent skip
        print(f"[SCAN ERROR] {url} → {e}")
        return None


# =============================================================================
# run_scan() — Flask background thread, SocketIO progress, DB update
# Struktur flow SAMA dengan Script B, engine diganti deepfocus.
# =============================================================================

def run_scan(scan_id, domain, username, bot_token, chat_id):
    from dotenv import load_dotenv
    load_dotenv()
    bot_token       = os.getenv("BOT_TOKEN", bot_token)
    chat_id         = os.getenv("CHAT_ID", chat_id)
    serper_key      = os.getenv("SERPER_API_KEY", _SERPER_API_KEY)

    global _gemini_calls, _gemini_key_index
    _gemini_calls     = 0
    _gemini_key_index = 0

    visited      = set()
    visited_lock = Lock()

    try:
        all_urls      = set()
        total_keywords = sum(len(KEYWORDS[c]["words"]) for c in KEYWORDS)
        done = 0

        # ── Phase 1: Dorking ─────────────────────────────────────────────────
        socketio.emit('scan_progress', {
            'scan_id': scan_id,
            'message': 'Memulai dorking intelligence...',
            'percent': 0
        })

        for category in KEYWORDS:
            for word in KEYWORDS[category]["words"]:
                all_urls.update(_search_dork(domain, word, serper_key))
                done += 1
                percent = int((done / total_keywords) * 25)
                socketio.emit('scan_progress', {
                    'scan_id': scan_id,
                    'message': f'Dorking: {word}',
                    'percent': percent
                })

        # ── Phase 2: Deep Crawl ───────────────────────────────────────────────
        socketio.emit('scan_progress', {
            'scan_id': scan_id,
            'message': 'Deep crawling domain...',
            'percent': 25
        })

        for root in [f"https://{domain}", f"http://{domain}"]:
            all_urls.update(_deep_crawl(root, domain))

        socketio.emit('scan_progress', {
            'scan_id': scan_id,
            'message': f'Total URL ditemukan: {len(all_urls)}. Memulai inspeksi...',
            'percent': 40
        })

        # ── Phase 3: Content scanning ─────────────────────────────────────────
        results    = []
        total_urls = len(all_urls)
        scanned    = 0

        with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as executor:
            futures = [
                executor.submit(_scan_url, url, domain, scan_id, visited, visited_lock)
                for url in all_urls
            ]
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                scanned += 1
                if result and result["score"] > 0:
                    results.append(result)
                percent = 40 + int((scanned / max(total_urls, 1)) * 55)
                socketio.emit('scan_progress', {
                    'scan_id': scan_id,
                    'message': f'Inspeksi URL ({scanned}/{total_urls}) — '
                               f'{len(results)} temuan',
                    'percent': percent
                })

        results.sort(key=lambda x: x["score"], reverse=True)

        socketio.emit('scan_progress', {
            'scan_id': scan_id,
            'message': f'Scan selesai. {len(results)} URL terdeteksi.',
            'percent': 99
        })

        # ── Hitung summary ────────────────────────────────────────────────────
        critical = sum(1 for r in results if r["severity"] == "CRITICAL")
        high     = sum(1 for r in results if r["severity"] == "HIGH")
        medium   = sum(1 for r in results if r["severity"] == "MEDIUM")
        low      = sum(1 for r in results if r["severity"] == "LOW")

        # ── Simpan JSON ───────────────────────────────────────────────────────
        result_file = f"result_{domain}.json"
        save_json_report(results, domain)

        # ── Update DB ─────────────────────────────────────────────────────────
        from app import create_app
        app = create_app()
        with app.app_context():
            scan_record = ScanHistory.query.get(scan_id)
            if scan_record:
                scan_record.status         = 'done'
                scan_record.finished_at    = datetime.utcnow()
                scan_record.total_findings = len(results)
                scan_record.critical       = critical
                scan_record.high           = high
                scan_record.medium         = medium
                scan_record.low            = low
                scan_record.result_file    = result_file
                db.session.commit()

        # ── Google Sheets export ──────────────────────────────────────────────
        try:
            from sheets_exporter import export_to_sheets
            with app.app_context():
                scan_record = ScanHistory.query.get(scan_id)
                export_to_sheets(domain, results, scan_record)
        except Exception as sheets_err:
            print(f"[sheets] Warning: {sheets_err}")

        # ── Telegram ──────────────────────────────────────────────────────────
        if bot_token and chat_id:
            try:
                from telegram_notifier import TelegramNotifier
                notif = TelegramNotifier(bot_token, chat_id)
                for r in results:
                    keywords = list({f["keyword"] for f in r.get("findings", [])})
                    notif.send_alert(
                        url=r["url"], score=r["score"],
                        baseline="CHANGED", keywords=keywords, domain=domain
                    )
                notif.send_summary(domain, results)
            except Exception as tg_err:
                print(f"[telegram] Warning: {tg_err}")

        # ── Emit selesai ke browser ───────────────────────────────────────────
        socketio.emit('scan_done', {
            'scan_id':  scan_id,
            'domain':   domain,
            'total':    len(results),
            'critical': critical,
            'high':     high,
            'medium':   medium,
            'low':      low,
            'results':  results[:50]
        })

    except Exception as e:
        import traceback
        print(f"[ERROR run_scan] {e}")
        traceback.print_exc()
        socketio.emit('scan_error', {'scan_id': scan_id, 'message': str(e)})
        from app import create_app
        app = create_app()
        with app.app_context():
            scan_record = ScanHistory.query.get(scan_id)
            if scan_record:
                scan_record.status = 'error'
                db.session.commit()


# =============================================================================
# ROUTES — TIDAK DIUBAH dari Script B
# =============================================================================

@scan.route('/scan', methods=['GET', 'POST'])
@login_required
def index():
    if request.method == 'GET':
        try:
            from models import ScanHistory as _SH, Domain as _D
            total_scans    = _SH.query.filter_by(status='done').count()
            total_critical = sum(s.critical for s in _SH.query.filter_by(status='done').all())
            total_domains  = _D.query.count()
            opds           = set(s.opd for s in _SH.query.all() if s.opd)
            total_opd      = len(opds)
            recent_scans   = _SH.query.order_by(_SH.started_at.desc()).limit(5).all()
        except Exception as e:
            print(f"[ERROR] GET scan: {e}")
            total_scans = total_critical = total_domains = total_opd = 0
            recent_scans = []
        return render_template('scan.html',
            user=current_user,
            total_scans=total_scans,
            total_critical=total_critical,
            total_domains=total_domains,
            total_opd=total_opd,
            recent_scans=recent_scans
        )

    if request.method == 'POST':
        domain    = request.form.get('domain', '').strip()
        bot_token = request.form.get('bot_token', '').strip()
        chat_id   = request.form.get('chat_id', '').strip()

        if not domain:
            return jsonify({'error': 'Domain tidak boleh kosong!'}), 400

        from app import create_app
        from models import extract_opd
        app = create_app()
        with app.app_context():
            scan_record = ScanHistory(
                domain=domain,
                scanned_by=current_user.username,
                status='running',
                opd=extract_opd(domain)
            )
            db.session.add(scan_record)
            db.session.commit()
            scan_id = scan_record.id

        t = threading.Thread(
            target=run_scan,
            args=(scan_id, domain, current_user.username, bot_token, chat_id)
        )
        t.daemon = True
        t.start()

        return jsonify({'scan_id': scan_id, 'domain': domain})

    return render_template('scan.html', user=current_user)


@scan.route('/history')
@login_required
def history():
    scans = ScanHistory.query.order_by(ScanHistory.started_at.desc()).all()
    return render_template('history.html', user=current_user, scans=scans)


@scan.route('/export/<int:scan_id>')
@login_required
def export(scan_id):
    from app import create_app
    app = create_app()
    with app.app_context():
        scan_record = ScanHistory.query.get(scan_id)
        if not scan_record or not scan_record.result_file:
            return "File tidak ditemukan", 404
        file_path = scan_record.result_file
        if not os.path.exists(file_path):
            return "File tidak ditemukan", 404
        return send_file(file_path, as_attachment=True)


@scan.route('/detail/<int:scan_id>')
@login_required
def detail(scan_id):
    from app import create_app
    app = create_app()
    with app.app_context():
        scan_record = ScanHistory.query.get(scan_id)
        if not scan_record:
            return "Scan tidak ditemukan", 404
        results = []
        if scan_record.result_file and os.path.exists(scan_record.result_file):
            with open(scan_record.result_file, 'r') as f:
                results = _json.load(f)
        return render_template(
            'detail.html',
            user=current_user,
            scan=scan_record,
            results=results
        )


@scan.route('/export-pdf/<int:scan_id>')
@login_required
def export_pdf(scan_id):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    import io

    from app import create_app
    app = create_app()
    with app.app_context():
        scan_record = ScanHistory.query.get(scan_id)
        if not scan_record:
            return "Scan tidak ditemukan", 404

        results = []
        if scan_record.result_file and os.path.exists(scan_record.result_file):
            with open(scan_record.result_file, 'r') as f:
                results = _json.load(f)

        buffer = io.BytesIO()
        doc    = SimpleDocTemplate(buffer, pagesize=A4,
                     rightMargin=2*cm, leftMargin=2*cm,
                     topMargin=2*cm, bottomMargin=2*cm)

        styles = getSampleStyleSheet()
        story  = []

        title_style = ParagraphStyle('title',
            fontSize=16, fontName='Helvetica-Bold',
            textColor=colors.HexColor('#1d4ed8'), spaceAfter=4)
        sub_style = ParagraphStyle('sub',
            fontSize=9, textColor=colors.grey, spaceAfter=20)

        story.append(Paragraph('LAPORAN AUTODORK', title_style))
        story.append(Paragraph(
            f'CSIRT Diskominfo Jateng — {scan_record.domain}', sub_style))

        info_data = [
            ['Domain',        scan_record.domain],
            ['Discan oleh',   scan_record.scanned_by],
            ['Waktu mulai',   scan_record.started_at.strftime('%d/%m/%Y %H:%M')],
            ['Waktu selesai', scan_record.finished_at.strftime('%d/%m/%Y %H:%M')
                              if scan_record.finished_at else '-'],
            ['Total temuan',  str(scan_record.total_findings)],
        ]
        info_table = Table(info_data, colWidths=[4*cm, 12*cm])
        info_table.setStyle(TableStyle([
            ('FONTNAME',     (0,0), (-1,-1), 'Helvetica'),
            ('FONTSIZE',     (0,0), (-1,-1), 9),
            ('TEXTCOLOR',    (0,0), (0,-1),  colors.HexColor('#1d4ed8')),
            ('FONTNAME',     (0,0), (0,-1),  'Helvetica-Bold'),
            ('ROWBACKGROUNDS',(0,0),(-1,-1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID',         (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
            ('PADDING',      (0,0), (-1,-1), 6),
        ]))
        story.append(info_table)
        story.append(Spacer(1, 0.5*cm))

        summary_data = [
            ['Critical', 'High', 'Medium', 'Low'],
            [str(scan_record.critical), str(scan_record.high),
             str(scan_record.medium),   str(scan_record.low)],
        ]
        summary_table = Table(summary_data, colWidths=[4*cm, 4*cm, 4*cm, 4*cm])
        summary_table.setStyle(TableStyle([
            ('FONTNAME',  (0,0), (-1,-1), 'Helvetica-Bold'),
            ('FONTSIZE',  (0,0), (-1,0),  9),
            ('FONTSIZE',  (0,1), (-1,1),  14),
            ('ALIGN',     (0,0), (-1,-1), 'CENTER'),
            ('TEXTCOLOR', (0,1), (0,1),   colors.HexColor('#dc2626')),
            ('TEXTCOLOR', (1,1), (1,1),   colors.HexColor('#d97706')),
            ('TEXTCOLOR', (2,1), (2,1),   colors.HexColor('#ca8a04')),
            ('TEXTCOLOR', (3,1), (3,1),   colors.HexColor('#16a34a')),
            ('BACKGROUND',(0,0), (-1,0),  colors.HexColor('#1d4ed8')),
            ('TEXTCOLOR', (0,0), (-1,0),  colors.white),
            ('GRID',      (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
            ('PADDING',   (0,0), (-1,-1), 8),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 0.5*cm))

        table_data = [['#', 'URL', 'Score', 'Severity', 'Confidence', 'Flags']]
        for i, r in enumerate(results[:100], 1):
            url    = r['url'][:65] + '...' if len(r['url']) > 65 else r['url']
            flags  = []
            if r.get('url_path_details'):  flags.append('URL')
            if r.get('injection_details'): flags.append('INJ')
            if r.get('hidden_details'):    flags.append('HID')
            if r.get('redirect_details'):  flags.append('RDR')
            if r.get('obfusc_details'):    flags.append('OBF')
            gv = r.get('gemini_verdict')
            if gv:
                flags.append({'TRUE_POSITIVE':'AI:TP','FALSE_POSITIVE':'AI:FP',
                               'UNCERTAIN':'AI:?'}.get(gv.get('verdict',''),''))
            table_data.append([
                str(i), url, str(r['score']),
                r['severity'], f"{r.get('confidence', 0)}%",
                ' '.join(flags)
            ])

        result_table = Table(table_data,
            colWidths=[0.8*cm, 9*cm, 1.5*cm, 2.5*cm, 2*cm, 2.2*cm])
        sev_colors = {
            'CRITICAL': colors.HexColor('#dc2626'),
            'HIGH':     colors.HexColor('#d97706'),
            'MEDIUM':   colors.HexColor('#ca8a04'),
            'LOW':      colors.HexColor('#16a34a'),
        }
        table_style = [
            ('FONTNAME',      (0,0), (-1,0),  'Helvetica-Bold'),
            ('FONTSIZE',      (0,0), (-1,-1), 7),
            ('BACKGROUND',    (0,0), (-1,0),  colors.HexColor('#1d4ed8')),
            ('TEXTCOLOR',     (0,0), (-1,0),  colors.white),
            ('ALIGN',         (2,0), (-1,-1), 'CENTER'),
            ('GRID',          (0,0), (-1,-1), 0.3, colors.HexColor('#e2e8f0')),
            ('PADDING',       (0,0), (-1,-1), 4),
            ('ROWBACKGROUNDS',(0,1), (-1,-1), [colors.HexColor('#f8fafc'), colors.white]),
        ]
        for i, r in enumerate(results[:100], 1):
            sev = r['severity']
            if sev in sev_colors:
                table_style.append(('TEXTCOLOR',  (3,i), (3,i), sev_colors[sev]))
                table_style.append(('FONTNAME',   (3,i), (3,i), 'Helvetica-Bold'))
        result_table.setStyle(TableStyle(table_style))
        story.append(result_table)

        doc.build(story)
        buffer.seek(0)
        return send_file(
            buffer, as_attachment=True,
            download_name=f'autodork_{scan_record.domain}_'
                          f'{scan_record.started_at.strftime("%Y%m%d")}.pdf',
            mimetype='application/pdf'
        )


@scan.route('/rekap')
@login_required
def rekap():
    from app import create_app
    from models import ScanHistory
    from collections import defaultdict

    app = create_app()
    with app.app_context():
        scans    = ScanHistory.query.filter_by(status='done').all()
        opd_data = defaultdict(lambda: {
            'total_scan': 0, 'total_critical': 0, 'total_high': 0,
            'total_medium': 0, 'total_low': 0, 'total_findings': 0,
            'domains': set(), 'last_scan': None
        })
        for s in scans:
            opd = s.opd or 'unknown'
            opd_data[opd]['total_scan']      += 1
            opd_data[opd]['total_critical']  += s.critical
            opd_data[opd]['total_high']      += s.high
            opd_data[opd]['total_medium']    += s.medium
            opd_data[opd]['total_low']       += s.low
            opd_data[opd]['total_findings']  += s.total_findings
            opd_data[opd]['domains'].add(s.domain)
            if not opd_data[opd]['last_scan'] or s.started_at > opd_data[opd]['last_scan']:
                opd_data[opd]['last_scan'] = s.started_at

        result = []
        for opd, data in opd_data.items():
            result.append({
                'opd':            opd,
                'total_scan':     data['total_scan'],
                'total_critical': data['total_critical'],
                'total_high':     data['total_high'],
                'total_medium':   data['total_medium'],
                'total_low':      data['total_low'],
                'total_findings': data['total_findings'],
                'domains':        list(data['domains']),
                'last_scan':      data['last_scan']
            })
        result.sort(key=lambda x: x['total_critical'], reverse=True)
        return render_template('rekap.html', user=current_user, opd_list=result)


@scan.route('/delete/<int:scan_id>', methods=['POST'])
@login_required
def delete_scan(scan_id):
    from app import create_app
    app = create_app()
    with app.app_context():
        scan_record = ScanHistory.query.get(scan_id)
        if not scan_record:
            return redirect(url_for('scan.history'))
        if scan_record.result_file and os.path.exists(scan_record.result_file):
            os.remove(scan_record.result_file)
        db.session.delete(scan_record)
        db.session.commit()
    flash(f'Scan {scan_record.domain} berhasil dihapus!', 'success')
    return redirect(url_for('scan.history'))


@scan.route('/api/scan-status/<int:scan_id>')
@login_required
def scan_status(scan_id):
    from app import create_app
    app = create_app()
    with app.app_context():
        scan_record = ScanHistory.query.get(scan_id)
        if not scan_record:
            return jsonify({'status': 'not_found'})
        return jsonify({
            'status':   scan_record.status,
            'domain':   scan_record.domain,
            'critical': scan_record.critical,
            'high':     scan_record.high,
            'medium':   scan_record.medium,
            'low':      scan_record.low,
            'total':    scan_record.total_findings
        })
