"""
Deteksi konten berbahaya langsung dari slug/path URL
Tanpa perlu scan isi halaman
"""

# Keyword yang kalau ada di URL langsung suspicious
URL_SUSPICIOUS_PATTERNS = {
    "judi": [
        "slot", "casino", "roulette", "gambling", "betting",
        "jackpot", "togel", "poker", "blackjack", "baccarat",
        "spin", "gacor", "maxwin", "slotocash", "ibet",
        "taruhan", "judi"
    ],
    "porn": [
        "bokep", "xxx", "porn", "sex-video", "adult",
        "xnxx", "xvideos", "redtube", "onlyfans"
    ],
    "penggugur": [
        "cytotec", "misoprostol", "aborsi", "obat-telat",
        "penggugur", "gastrul"
    ],
    "pharma": [
        "viagra", "cialis", "levitra", "kamagra"
    ]
}

# Bobot untuk deteksi dari URL (lebih tinggi dari konten biasa)
URL_DETECTION_WEIGHT = 50


def detect_from_url(url: str) -> tuple:
    """
    Deteksi konten berbahaya dari URL slug
    Return: (score, category) atau (0, None)
    """
    from urllib.parse import urlparse
    parsed = urlparse(url.lower())
    path = parsed.path

    total_score = 0
    categories = []

    for category, patterns in URL_SUSPICIOUS_PATTERNS.items():
        for pattern in patterns:
            if f"/{pattern}" in path or f"-{pattern}" in path or f"{pattern}-" in path:
                total_score += URL_DETECTION_WEIGHT
                if category not in categories:
                    categories.append(category)
                break  # Satu kategori cukup satu match per URL

    return total_score, categories
