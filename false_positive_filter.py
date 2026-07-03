"""
false_positive_filter.py
Diambil dari DISCANJATENG v5 HYBRID + AI
Berisi Layer 1-3 + SEO Injection Detector untuk mengurangi false positive
"""

import re
import math
from urllib.parse import urlparse

# =========================
# NEGATION PATTERNS
# Frasa yang menunjukkan konten editorial/berita
# bukan konten berbahaya itu sendiri
# =========================

NEGATION_PATTERNS = [
    # Judi
    r"larang\w*\s+judi",
    r"berantas\w*\s+judi",
    r"bahaya\s+judi",
    r"anti\s+judi",
    r"cegah\w*\s+judi",
    r"tindak\w*\s+judi",
    r"sidak\w*\s+judi",
    r"judi\s+online\s+dilarang",
    r"terindikasi\s+judi",
    r"pemberantasan\s+judi",
    r"korban\s+judi",
    r"dampak\s+judi",
    r"warga\s+.{0,30}judi",
    r"judi\s+.{0,30}sanksi",
    r"judi\s+.{0,30}dicoret",

    # Porn/konten dewasa
    r"anti\s+pornografi",
    r"uu\s+pornografi",
    r"undang.undang\s+pornografi",
    r"bahaya\s+pornografi",
    r"konten\s+dewasa\s+.{0,20}disita",
    r"konten\s+dewasa\s+.{0,20}beredar",
    r"konten\s+dewasa\s+.{0,20}dilarang",

    # Obat/penggugur
    r"pemberantasan\s+obat",
    r"penangkapan\s+.{0,20}obat\s+ilegal",
    r"polisi\s+.{0,20}obat\s+ilegal",
    r"obat\s+ilegal\s+.{0,20}disita",
    r"waspada\s+.{0,20}obat",

    # Scam/penipuan
    r"waspada\s+.{0,30}penipuan",
    r"hati.hati\s+.{0,30}penipuan",
    r"hoaks\s+.{0,30}giveaway",
    r"hoaks\s+.{0,30}hadiah",
    r"modus\s+penipuan",
    r"penipuan\s+online",
    r"laporan\s+penipuan",

    # Pharma
    r"waspada\s+.{0,20}viagra",
    r"obat\s+palsu",
]

NEGATION_RADIUS = 300

# =========================
# BYPASS KEYWORDS
# Keyword sangat spesifik — selalu true positive
# =========================

SEO_INJECTION_BYPASS = [
    "slot gacor", "judi online", "situs judi", "casino online",
    "bandar slot", "agen judi", "akun pro", "rtp slot",
    "daftar slot", "bonus new member", "spin gratis", "maxwin",
    "bokep", "video porno", "nonton bokep", "download bokep",
    "xnxx", "xvideos",
    "jual cytotec", "jual misoprostol", "obat aborsi",
    "cara menggugurkan kandungan", "penggugur kandungan",
    "hacked by", "defaced by", "owned by", "pwned",
    "buy viagra", "cialis online", "order viagra online",
]


def calculate_score_v5(matches, weight):
    """Scoring baru pakai log1p — lebih fair, tidak linear"""
    return round(math.log1p(matches) * weight * 8)


# =========================
# LAYER 1 — URL PATH BONUS
# =========================

def url_path_bonus(findings, url_lower):
    """
    Jika keyword ditemukan di path URL (bukan query string),
    ini jauh lebih kredibel → bonus score.
    """
    bonus = 0
    try:
        path = urlparse(url_lower).path
    except:
        path = url_lower

    for f in findings:
        kw = f["keyword"].lower()
        kw_slug = re.sub(r'[^a-z0-9]', '-', kw)
        if kw in path or kw_slug in path:
            weight = f.get("weight", 1)
            bonus += calculate_score_v5(2, weight)

    return bonus


# =========================
# LAYER 2 — TITLE BONUS
# =========================

def title_bonus(findings, title_text):
    """
    Keyword di <title> halaman = jauh lebih spesifik → bonus score.
    """
    bonus = 0
    title_lower = title_text.lower()

    for f in findings:
        kw = f["keyword"].lower()
        if kw in title_lower:
            weight = f.get("weight", 1)
            bonus += calculate_score_v5(1, weight)

    return bonus


# =========================
# LAYER 3 — NEGATION CHECK
# =========================

def negation_penalty(findings, content_lower):
    """
    Deteksi konteks editorial/berita di sekitar keyword.

    Bypass keyword (slot gacor, bokep, dll) TIDAK ikut dihitung negasi.
    Kemunculannya di situs pemerintah = injeksi, bukan berita.

    Return multiplier (0.0 - 1.0):
    - 1.0  = tidak ada negasi, score penuh
    - 0.5  = ada negasi ringan
    - 0.2  = negasi kuat di semua keyword
    """
    if not findings:
        return 1.0

    bypass_keywords = {kw.lower() for kw in SEO_INJECTION_BYPASS}
    normal_findings = [f for f in findings if f["keyword"].lower() not in bypass_keywords]
    bypass_findings = [f for f in findings if f["keyword"].lower() in bypass_keywords]

    if not normal_findings:
        return 1.0

    has_bypass = len(bypass_findings) > 0

    negated_count = 0
    total_matches = sum(f["matches"] for f in normal_findings)

    for f in normal_findings:
        kw = f["keyword"].lower()
        for match in re.finditer(re.escape(kw), content_lower):
            start = max(match.start() - NEGATION_RADIUS, 0)
            end   = min(match.end() + NEGATION_RADIUS, len(content_lower))
            window = content_lower[start:end]
            for neg_pat in NEGATION_PATTERNS:
                if re.search(neg_pat, window):
                    negated_count += 1
                    break

    if total_matches == 0:
        return 1.0

    negation_ratio = negated_count / total_matches

    if negation_ratio >= 0.7:
        multiplier = 0.5 if has_bypass else 0.2
    elif negation_ratio >= 0.4:
        multiplier = 0.6 if has_bypass else 0.5
    elif negation_ratio > 0:
        multiplier = 0.85 if has_bypass else 0.8
    else:
        multiplier = 1.0

    return multiplier


# =========================
# SEO INJECTION DETECTOR
# =========================

def detect_seo_injection(soup, domain, findings):
    """
    Deteksi dua pola injection:

    Pola A — Anchor link eksternal mengandung keyword berbahaya
    Pola B — Keyword bypass ditemukan dalam konten (hidden text dll)

    Return (injection_score, injection_details)
    """
    from keywords import KEYWORDS

    injection_score = 0
    injection_details = []

    if soup is None:
        return injection_score, injection_details

    # Pola A: anchor link eksternal berbahaya
    try:
        for a_tag in soup.find_all("a", href=True):
            href = a_tag.get("href", "").strip()
            link_text = a_tag.get_text(separator=" ").strip().lower()

            if not href or not link_text:
                continue

            try:
                parsed_href = urlparse(href)
                is_external = (
                    parsed_href.netloc and domain not in parsed_href.netloc.lower()
                ) or (
                    href.startswith("http") and domain not in href.lower()
                )
            except:
                is_external = False

            if not is_external:
                continue

            for cat, data in KEYWORDS.items():
                for word in data["words"]:
                    if word.lower() in link_text:
                        weight = data["weight"]
                        bonus = calculate_score_v5(3, weight)
                        injection_score += bonus
                        injection_details.append({
                            "type": "external_anchor",
                            "keyword": word,
                            "category": cat,
                            "href": href[:100],
                            "anchor_text": link_text[:80],
                        })
    except Exception:
        pass

    # Pola B: bypass keyword tersembunyi
    try:
        full_text = soup.get_text(separator=" ").lower()
        for bypass_kw in SEO_INJECTION_BYPASS:
            if bypass_kw.lower() in full_text:
                already_found = any(
                    f["keyword"].lower() == bypass_kw.lower()
                    for f in findings
                )
                if not already_found:
                    injection_score += 30
                    injection_details.append({
                        "type": "hidden_bypass_keyword",
                        "keyword": bypass_kw,
                        "category": "injection",
                    })
    except Exception:
        pass

    return injection_score, injection_details


# =========================
# MAIN FILTER FUNCTION
# =========================

def apply_false_positive_filter(score, findings, url, title_text, content_lower, soup, domain):
    """
    Terapkan Layer 1-3 + SEO injection ke score yang sudah ada.

    Return (final_score, injection_details, layer_info_str)
    """
    url_lower = url.lower()

    # Layer 1: URL path bonus
    l1_bonus = url_path_bonus(findings, url_lower)

    # Layer 2: Title bonus
    l2_bonus = title_bonus(findings, title_text)

    # SEO Injection
    injection_score, injection_details = detect_seo_injection(soup, domain, findings)

    # Layer 3: Negation penalty
    neg_multiplier = negation_penalty(findings, content_lower)

    # Kalau ada injection, negasi tidak bisa turunkan lebih dari 50%
    if injection_details and neg_multiplier < 0.5:
        neg_multiplier = 0.5

    # Hitung final score
    final_score = round((score + l1_bonus + l2_bonus + injection_score) * neg_multiplier)
    final_score = max(final_score, 0)
    # TIDAK di-cap 100 — biarkan score natural supaya threshold bisa membedakan

    # Layer info untuk debug
    layer_info = []
    if l1_bonus > 0:
        layer_info.append(f"L1+{l1_bonus}")
    if l2_bonus > 0:
        layer_info.append(f"L2+{l2_bonus}")
    if neg_multiplier < 1.0:
        layer_info.append(f"L3x{neg_multiplier}")
    if injection_score > 0:
        layer_info.append(f"INJ+{injection_score}({len(injection_details)})")

    layer_str = " ".join(layer_info) if layer_info else "no_adjust"

    return final_score, injection_details, layer_str
