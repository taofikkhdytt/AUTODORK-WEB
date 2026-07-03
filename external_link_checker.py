from bs4 import BeautifulSoup
from urllib.parse import urlparse

WHITELIST_DOMAINS = {
    "google.com", "google.co.id", "maps.google.com",
    "drive.google.com", "docs.google.com",
    "youtube.com", "youtu.be", "facebook.com",
    "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "tiktok.com",
    "whatsapp.com", "wa.me", "telegram.org",
    "github.com", "gitlab.com",
    "wikipedia.org", "openstreetmap.org",
    "go.id", "kominfo.go.id", "kemkes.go.id", "bps.go.id"
}

def is_whitelisted(host):
    host = host.lower()
    for allowed in WHITELIST_DOMAINS:
        if host == allowed or host.endswith("." + allowed):
            return True
    return False

def detect_external_links(content, domain):
    soup = BeautifulSoup(content, "html.parser")
    score = 0
    external_domains = set()
    target_domain = domain.lower()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href.startswith(("http://", "https://")):
            continue
        try:
            parsed = urlparse(href)
            host = parsed.netloc.lower()
            if target_domain in host:
                continue
            if is_whitelisted(host):
                continue
            external_domains.add(host)
        except:
            pass

    unique_count = len(external_domains)
    if unique_count >= 20:
        score += 15
    elif unique_count >= 10:
        score += 10
    elif unique_count >= 5:
        score += 5

    return score
