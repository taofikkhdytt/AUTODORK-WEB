"""
AI Validator untuk AUTODORK
Layer 1: Rule Engine (gratis, instant)
Layer 2: Gemini API (gratis)
"""

import re
import json
import os
from dotenv import load_dotenv

load_dotenv()
import os
from dotenv import load_dotenv

load_dotenv()


CSS_FP_PATTERNS = [
    r'justify-content\s*:\s*space-between',
    r'justify-between',
    r'flex-stack',
    r'align-items',
    r'data-slot=',
    r'time-slot',
    r'slot=["\'](icon|button|content|header|footer|main|aside)',
    r'__next.*slot',
]

HIDDEN_INJECTION_PATTERNS = [
    r'display\s*:\s*none["\s;].*?(slot|judi|togel|gacor|bet|casino)',
    r'visibility\s*:\s*hidden["\s;].*?(slot|judi|togel|gacor|bet|casino)',
    r'font-size\s*:\s*[01]px',
    r'opacity\s*:\s*0[.\s;]',
    r'position\s*:\s*fixed.*?font-size\s*:\s*1px',
]

LEGITIMATE_CONTEXT = {
    'deposit': [r'deposit\.perpus\.', r'ruang.deposit', r'biblio.*deposit', r'call.number.*deposit'],
    'bet': [r'justify.*between', r'space-between', r'flex.*between', r'between.*align', r'navbar.*between'],
    'slot': [r'data-slot=', r'time-?slot', r'slot.*icon', r'parkir.*slot', r'slot.*parkir'],
    'withdraw': [r'withdrawconsent', r'withdraw.*privacy', r'privacy.*withdraw'],
    'jackpot': [r'jackpot.*pak.gub', r'jackpot.*izin', r'membuka.*judi.*jackpot'],
}

EDITORIAL_CONTEXT_PATTERNS = [
    r'waspada.*judi', r'berantas.*judi', r'larang.*judi', r'larangan.*judi',
    r'hoaks.*judi', r'\[hoaks\].*judi', r'judi.*hoaks', r'kecandungan.*judi',
    r'bahaya.*judi', r'pemberantasan.*judi', r'anti.judi', r'tindak.*lanjut.*judi',
    r'sidak.*judi', r'sanksi.*judi', r'literasi.*keuangan',
]

DEFACE_TITLE_PATTERNS = [
    r'slot\s+gacor', r'situs\s+(slot|togel|judi)', r'bandar\s+(slot|togel|judi)',
    r'agen\s+(slot|togel|judi)', r'daftar\s+slot', r'link\s+(slot|togel)',
    r'(zeus|mahjong|olympus|starlight).*gacor', r'mr\d+.*zeus',
    r'xnxx\.com.*bokep', r'nonton.*bokep', r'santuy\d+d.*togel', r'linetogel',
]


GEMINI_API_KEYS = [

GEMINI_API_KEYS = [k for k in GEMINI_API_KEYS if k]
    os.getenv("GEMINI_API_KEY_1"),
    os.getenv("GEMINI_API_KEY_2"),
    os.getenv("GEMINI_API_KEY_3"),
]

import time
_gemini_key_index = 0
_gemini_key_status = {key: 0 for key in GEMINI_API_KEYS}

def _get_next_gemini_key():
    global _gemini_key_index
    now = time.time()
    total = len(GEMINI_API_KEYS)
    for _ in range(total):
        key = GEMINI_API_KEYS[_gemini_key_index]
        _gemini_key_index = (_gemini_key_index + 1) % total
        if _gemini_key_status.get(key, 0) <= now:
            return key
    return None

def _mark_key_cooldown(key, seconds=60):
    _gemini_key_status[key] = time.time() + seconds

def _has_hidden_injection(snippets):
    combined = ' '.join(snippets).lower()
    for pattern in HIDDEN_INJECTION_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE | re.DOTALL):
            return True
    if re.search(r'display\s*:\s*none', combined) or re.search(r'visibility\s*:\s*hidden', combined):
        for kw in ['slot','gacor','togel','judi','casino','bet88','zeus slot','maxwin','jackpot','akun pro','bandar']:
            if kw in combined:
                return True
    return False


def _is_title_defaced(snippets):
    combined = ' '.join(snippets).lower()
    for pattern in DEFACE_TITLE_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            return True
    return False


def _count_unique_judi_keywords(findings):
    judi_keywords = set()
    for f in findings:
        if f.get('category') in ('judi', 'porn', 'penggugur'):
            kw = f.get('keyword', '').lower()
            if kw not in ('bet', 'slot', 'deposit'):
                judi_keywords.add(kw)
            elif f.get('matches', 0) > 5:
                judi_keywords.add(kw)
    return len(judi_keywords)


def _is_css_only_match(findings):
    if not findings:
        return False
    all_fp = True
    for f in findings:
        snippet = f.get('snippet', '').lower()
        keyword = f.get('keyword', '').lower()
        if not snippet:
            continue
        is_fp = False
        for pattern in CSS_FP_PATTERNS:
            if re.search(pattern, snippet, re.IGNORECASE):
                is_fp = True
                break
        if keyword in LEGITIMATE_CONTEXT:
            for leg_pattern in LEGITIMATE_CONTEXT[keyword]:
                if re.search(leg_pattern, snippet, re.IGNORECASE):
                    is_fp = True
                    break
        if not is_fp:
            all_fp = False
            break
    return all_fp


def _is_editorial_content(url, snippets):
    combined = (url + ' ' + ' '.join(snippets)).lower()
    editorial_count = 0
    for pattern in EDITORIAL_CONTEXT_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            editorial_count += 1
    for pattern in [r'waspada.*judi', r'berantas.*judi', r'larang.*judi',
                    r'hoaks.*judi', r'isu-hoaks', r'kecandungan.*judi',
                    r'literasi-keuangan', r'anti-judi']:
        if re.search(pattern, url, re.IGNORECASE):
            editorial_count += 2
    return editorial_count >= 2


def _is_laporgub_false_positive(url, findings):
    if 'laporgub.jatengprov.go.id' not in url:
        return False
    suspicious_keywords = set()
    for f in findings:
        kw = f.get('keyword', '').lower()
        snippet = f.get('snippet', '').lower()
        if kw == 'bet' and any(p in snippet for p in ['justify-between', 'space-between', 'flex-stack']):
            continue
        if kw in ('judi online', 'togel', 'agen judi', 'situs judi') and \
           any(p in snippet for p in ['bandar', 'laporan', 'meresahkan', 'tindak lanjut', 'pemberantasan', 'taruhan', 'arisan']):
            continue
        suspicious_keywords.add(kw)
    return len(suspicious_keywords) == 0


def _get_all_snippets(findings):
    return [f.get('snippet', '') for f in findings if f.get('snippet')]


def rule_engine_validate(result):
    url = result.get('url', '')
    score = result.get('score', 0)
    findings = result.get('findings', [])
    snippets = _get_all_snippets(findings)

    if _is_title_defaced(snippets):
        return {'verdict': 'TRUE_POSITIVE', 'confidence': 98, 'layer': 'rule_engine',
                'reason': 'Title halaman telah diganti menjadi situs judi/slot/porn — indikasi full defacement.'}

    if _has_hidden_injection(snippets):
        return {'verdict': 'TRUE_POSITIVE', 'confidence': 97, 'layer': 'rule_engine',
                'reason': 'Ditemukan hidden injection (display:none/visibility:hidden) berisi konten judi.'}

    unique_kw = _count_unique_judi_keywords(findings)
    if score >= 500 and unique_kw >= 5:
        return {'verdict': 'TRUE_POSITIVE', 'confidence': 95, 'layer': 'rule_engine',
                'reason': f'Score {score} dengan {unique_kw} keyword judi unik — halaman terkompromi.'}

    for path in ['/sg/', '/apkgames/', '/slot/', '/judi/', '/togel/', '/casino/',
                 '/bokep/', '/xnxx/', '/pg-soft/', '/zeus/', '/akun-pro-', '/slot-gacor']:
        if path in url.lower():
            return {'verdict': 'TRUE_POSITIVE', 'confidence': 93, 'layer': 'rule_engine',
                    'reason': f'URL path mengandung "{path}" — direktori judi ditemukan di server pemerintah.'}

    if _is_laporgub_false_positive(url, findings):
        return {'verdict': 'FALSE_POSITIVE', 'confidence': 90, 'layer': 'rule_engine',
                'reason': 'Halaman laporgub berisi laporan warga tentang judi — bukan halaman terinfeksi.'}

    if findings and _is_css_only_match(findings):
        return {'verdict': 'FALSE_POSITIVE', 'confidence': 92, 'layer': 'rule_engine',
                'reason': 'Semua keyword match berasal dari CSS class/attribute — bukan konten berbahaya.'}

    if _is_editorial_content(url, snippets):
        if not _has_hidden_injection(snippets):
            return {'verdict': 'FALSE_POSITIVE', 'confidence': 88, 'layer': 'rule_engine',
                    'reason': 'Halaman berisi konten berita/edukasi yang membahas judi, bukan mempromosikan.'}

    if score <= 30 and len(findings) <= 2:
        if all(not f.get('snippet') for f in findings):
            return {'verdict': 'FALSE_POSITIVE', 'confidence': 85, 'layer': 'rule_engine',
                    'reason': 'Score rendah dengan snippet kosong — kemungkinan besar false positive.'}

    if 'deposit.perpus.' in url and findings:
        if all(f.get('keyword') in ('deposit', 'bet') for f in findings):
            return {'verdict': 'FALSE_POSITIVE', 'confidence': 95, 'layer': 'rule_engine',
                    'reason': 'deposit.perpus adalah subdomain layanan perpustakaan — bukan situs judi.'}

    return None


def _build_prompt(results_batch):
    items = []
    for i, r in enumerate(results_batch, 1):
        findings_summary = []
        for f in r.get('findings', [])[:5]:
            findings_summary.append(
                f"  - [{f.get('category')}] keyword='{f.get('keyword')}' "
                f"matches={f.get('matches')} snippet=\"{f.get('snippet', '')[:100]}\""
            )
        items.append(
            f"URL {i}: {r.get('url')}\n"
            f"Score: {r.get('score')} | Severity: {r.get('severity')}\n"
            f"Findings:\n" + '\n'.join(findings_summary)
        )
    return f"""Kamu adalah analis keamanan siber CSIRT Pemerintah Provinsi Jawa Tengah.
Tentukan apakah URL berikut TRUE_POSITIVE (halaman pemerintah terinfeksi konten berbahaya) atau FALSE_POSITIVE (keyword match tidak berbahaya).
FALSE POSITIVE umum: keyword "bet" di CSS, "deposit" di nama layanan perpustakaan, "slot" di atribut HTML, artikel berita ANTI-judi.
TRUE POSITIVE kuat: display:none berisi link judi, title halaman jadi situs slot, direktori /sg/ /apkgames/ berisi konten judi.

{chr(10).join(items)}

Jawab HANYA JSON array tanpa teks lain:
[{{"url_index":1,"verdict":"TRUE_POSITIVE atau FALSE_POSITIVE","confidence":0-100,"reason":"penjelasan singkat bahasa Indonesia"}}]"""


def validate_results(results, gemini_api_key=""):
    import urllib.request as _ureq

    validated = []
    needs_ai = []

    print(f"[AI Validator] Memulai validasi {len(results)} URL...")

    for i, result in enumerate(results):
        rule_result = rule_engine_validate(result)
        if rule_result is not None:
            result['ai_validation'] = rule_result
            validated.append((i, result))
        else:
            needs_ai.append((i, result))

    print(f"[AI Validator] Rule engine: {len(validated)} resolved, {len(needs_ai)} perlu AI")

    if needs_ai and gemini_api_key:
        BATCH_SIZE = 10
        for batch_start in range(0, len(needs_ai), BATCH_SIZE):
            batch = needs_ai[batch_start:batch_start + BATCH_SIZE]
            batch_results = [r for _, r in batch]
            print(f"[AI Validator] Kirim batch {batch_start//BATCH_SIZE + 1} ({len(batch)} URL) ke Gemini...")

            prompt = _build_prompt(batch_results)
            payload = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 1000}
            }).encode('utf-8')

            api_key = _get_next_gemini_key() or gemini_api_key
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            req = _ureq.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")

            try:
                with _ureq.urlopen(req, timeout=30) as response:
                    data = json.loads(response.read().decode('utf-8'))
                    text = data['candidates'][0]['content']['parts'][0]['text'].strip()
                    if '```' in text:
                        text = re.sub(r'```(?:json)?', '', text).strip('`').strip()
                    ai_results = json.loads(text)
                    for ai_item in ai_results:
                        idx = ai_item.get('url_index', 1) - 1
                        if 0 <= idx < len(batch):
                            orig_idx, result = batch[idx]
                            result['ai_validation'] = {
                                'verdict': ai_item.get('verdict', 'UNCERTAIN'),
                                'confidence': ai_item.get('confidence', 50),
                                'layer': 'gemini_ai',
                                'reason': ai_item.get('reason', '-')
                            }
                            validated.append((orig_idx, result))
            except Exception as e:
                print(f"[AI Validator] Batch error: {e}")
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    if api_key:
                        _mark_key_cooldown(api_key, 60)
                for orig_idx, result in batch:
                    result['ai_validation'] = {
                        'verdict': 'UNCERTAIN', 'confidence': 50,
                        'layer': 'fallback', 'reason': 'AI validation gagal, perlu review manual.'
                    }
                    validated.append((orig_idx, result))

    elif needs_ai and not gemini_api_key:
        for orig_idx, result in needs_ai:
            result['ai_validation'] = {
                'verdict': 'UNCERTAIN', 'confidence': 50,
                'layer': 'no_api_key', 'reason': 'Kasus abu-abu — perlu review manual.'
            }
            validated.append((orig_idx, result))

    validated.sort(key=lambda x: x[0])
    final_results = [r for _, r in validated]

    tp  = sum(1 for r in final_results if r.get('ai_validation', {}).get('verdict') == 'TRUE_POSITIVE')
    fp  = sum(1 for r in final_results if r.get('ai_validation', {}).get('verdict') == 'FALSE_POSITIVE')
    unc = sum(1 for r in final_results if r.get('ai_validation', {}).get('verdict') == 'UNCERTAIN')
    print(f"[AI Validator] Selesai: {tp} TP, {fp} FP, {unc} Uncertain")

    return final_results
