import requests
import json
import os
import re

CACHE_FILE = "instansi_cache.json"

# Mapping manual sebagai fallback
MANUAL_MAPPING = {
    "dp3akb": "DINAS PEMBERDAYAAN PEREMPUAN, PERLINDUNGAN ANAK DAN KELUARGA BERENCANA",
    "diskominfo": "DINAS KOMUNIKASI DAN INFORMATIKA",
    "bpkad": "BADAN PENGELOLA KEUANGAN DAN ASET DAERAH",
    "dinkes": "DINAS KESEHATAN",
    "disdik": "DINAS PENDIDIKAN DAN KEBUDAYAAN",
    "dprd": "DEWAN PERWAKILAN RAKYAT DAERAH",
    "bappeda": "BADAN PERENCANAAN PEMBANGUNAN DAERAH",
    "bkd": "BADAN KEPEGAWAIAN DAERAH",
    "dishub": "DINAS PERHUBUNGAN",
    "dputr": "DINAS PEKERJAAN UMUM DAN TATA RUANG",
    "dpubinmarcipka": "DINAS PEKERJAAN UMUM BINA MARGA, CIPTA KARYA DAN TATA RUANG",
    "dinsos": "DINAS SOSIAL",
    "disnakertrans": "DINAS TENAGA KERJA DAN TRANSMIGRASI",
    "distanbun": "DINAS PERTANIAN DAN PERKEBUNAN",
    "disperindag": "DINAS PERINDUSTRIAN DAN PERDAGANGAN",
    "dislhk": "DINAS LINGKUNGAN HIDUP DAN KEHUTANAN",
    "diskop": "DINAS KOPERASI DAN USAHA KECIL MENENGAH",
    "disparpora": "DINAS KEPEMUDAAN, OLAHRAGA DAN PARIWISATA",
    "dindukcapil": "DINAS KEPENDUDUKAN DAN PENCATATAN SIPIL",
    "bpbd": "BADAN PENANGGULANGAN BENCANA DAERAH",
    "bppt": "BADAN PENANAMAN MODAL DAN PELAYANAN TERPADU",
    "inspektorat": "INSPEKTORAT DAERAH",
    "setda": "SEKRETARIAT DAERAH",
    "ppid": "PEJABAT PENGELOLA INFORMASI DAN DOKUMENTASI",
    "rsud": "RUMAH SAKIT UMUM DAERAH",
    "rsjd": "RUMAH SAKIT JIWA DAERAH",
    "satpol": "SATUAN POLISI PAMONG PRAJA",
    "bakesbangpol": "BADAN KESATUAN BANGSA DAN POLITIK",
    "bpsdmd": "BADAN PENGEMBANGAN SUMBER DAYA MANUSIA DAERAH",
    "pajak": "BADAN PENDAPATAN DAERAH",
    "bpenda": "BADAN PENDAPATAN DAERAH",
    "data": "DINAS KOMUNIKASI DAN INFORMATIKA",
    "diskominfo": "DINAS KOMUNIKASI DAN INFORMATIKA PROVINSI JAWA TENGAH",
    "dp3akb": "DINAS PEMBERDAYAAN PEREMPUAN, PERLINDUNGAN ANAK DAN KELUARGA BERENCANA",
    "ppid": "PEJABAT PENGELOLA INFORMASI DAN DOKUMENTASI",
    "dpubinmarcipka": "DINAS PEKERJAAN UMUM BINA MARGA, CIPTA KARYA DAN TATA RUANG",
    "jatengprov": "PEMERINTAH PROVINSI JAWA TENGAH",
}

def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_cache(cache):
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)
    except:
        pass

def extract_subdomain(domain):
    """Ambil subdomain pertama dari domain"""
    parts = domain.split(".")
    if parts[0] == "www":
        parts = parts[1:]
    return parts[0].lower()

def scrape_opd_jateng(subdomain):
    """Coba scrape nama instansi dari website resmi jateng"""
    try:
        urls_to_try = [
            f"https://{subdomain}.jatengprov.go.id",
            f"https://www.{subdomain}.jatengprov.go.id",
        ]
        headers = {"User-Agent": "Mozilla/5.0"}
        for url in urls_to_try:
            try:
                res = requests.get(url, timeout=8, headers=headers, verify=False)
                # Cari di title
                title_match = re.search(r'<title>(.*?)</title>', res.text, re.I | re.S)
                if title_match:
                    title = title_match.group(1).strip()
                    # Bersihkan title
                    title = re.sub(r'\s*[-|–]\s*.*$', '', title).strip()
                    title = re.sub(r'\s+', ' ', title)
                    if len(title) > 5 and len(title) < 200:
                        import html as html_mod
                        title = html_mod.unescape(title)
                        title = title.split('–')[0].split('-')[0].strip()
                        return title.upper()

                # Cari di meta description atau og:title
                og_match = re.search(r'og:title.*?content=["\']([^"\']+)["\']', res.text, re.I)
                if og_match:
                    return og_match.group(1).strip().upper()
            except:
                continue
    except:
        pass
    return None

def resolve_instansi(domain):
    """
    Resolve nama instansi lengkap dari domain.
    Urutan: cache → scrape → manual mapping → subdomain uppercase
    """
    import urllib3
    urllib3.disable_warnings()

    cache = load_cache()

    # Cek cache dulu
    if domain in cache:
        return cache[domain]

    subdomain = extract_subdomain(domain)

    # Cek manual mapping DULU sebelum scraping
    if subdomain in MANUAL_MAPPING:
        result = MANUAL_MAPPING[subdomain]
        cache[domain] = result
        save_cache(cache)
        return result

    # Coba scrape dari website (kalau tidak ada di manual mapping)
    scraped = scrape_opd_jateng(subdomain)
    # Filter hasil scraping yang tidak valid
    invalid_keywords = ["request rejected", "forbidden", "error", "403", "blocked"]
    is_valid = scraped and len(scraped) > 5 and not any(kw in scraped.lower() for kw in invalid_keywords)
    if is_valid:
        cache[domain] = scraped
        save_cache(cache)
        return scraped

    # Last resort: subdomain uppercase
    result = f"OPD - {subdomain.upper()}"
    cache[domain] = result
    save_cache(cache)
    return result


if __name__ == "__main__":
    # Test
    test_domains = [
        "dp3akb.jatengprov.go.id",
        "diskominfo.jatengprov.go.id",
        "bpkad.jatengprov.go.id",
        "ppid.dpubinmarcipka.jatengprov.go.id",
    ]
    for d in test_domains:
        print(f"{d} → {resolve_instansi(d)}")
