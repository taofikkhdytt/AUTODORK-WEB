WHITELIST_DOMAINS = [
    'ejournal.jatengprov.go.id',
    'data.jatengprov.go.id',
]

WHITELIST_PATTERNS = [
    '/hoaks/',
    '/category/hoaks',
    '/beritadaerah/',
    '/publik/',
    '/editor/',
    '/page/',
    '/jelajah',
    '/perpus/',
]


def is_whitelisted(url: str) -> bool:
    from urllib.parse import urlparse
    parsed = urlparse(url.lower())
    domain = parsed.netloc
    path = parsed.path

    for wd in WHITELIST_DOMAINS:
        if wd in domain:
            return True

    for pattern in WHITELIST_PATTERNS:
        if pattern in path:
            return True

    return False
