import random
import requests
from fake_useragent import UserAgent

import ProxyGenerator


CLOUDFLARE_BLOCK_CODES = [
    403,  # Forbidden (most common Cloudflare block)
    429,  # Too Many Requests (rate limiting)
    503,  # Service Unavailable (often during DDoS protection)
    520,  # Web Server Returned an Unknown Error
    521,  # Web Server Is Down
    522,  # Connection Timed Out
    523,  # Origin Is Unreachable
    524,  # A Timeout Occurred
    525,  # SSL Handshake Failed
    526,  # Invalid SSL Certificate
    530  # Site Frozen/Generic Error
]

CLOUDFLARE_INDICATOR_HEADERS = [
    "cf-mitigated",  # Challenge page
    "cf-chl-bypass",  # CAPTCHA challenge
    "cf-ray",  # Cloudflare's unique request ID
    "server"  # Will be "cloudflare" if served by CF
]

CLOUDFLARE_BLOCK_STRINGS = [
    "Access denied",
    "Your IP has been banned",
    "Cloudflare Ray ID",
    "DDoS protection",
    "captcha-bypass",
    "javascript challenge",
    "rate limit exceeded"
]


def is_cloudflare_blocked(response):
    # Check status code
    if response.status_code in CLOUDFLARE_BLOCK_CODES:
        return True

    # Check headers
    if any(header in response.headers for header in CLOUDFLARE_INDICATOR_HEADERS):
        return True

    # Check response text
    if any(indicator in response.text for indicator in CLOUDFLARE_BLOCK_STRINGS):
        return True

    return False


def get(url, proxy: dict = None, params: dict = None, target_status_code: int = 200, attempts: int = 1):
    if not proxy:
        proxy = ProxyGenerator.dict_proxy()

    user_agent = UserAgent().random
    accept_headers = [
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "text/html,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "application/json,text/html;q=0.9,*/*;q=0.8",
        "text/html;q=0.8,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.7",
    ]
    accept_languages = [
        "en-US,en;q=0.9",
        "en;q=0.7",
        "en-US;q=0.9,en;q=0.8"
    ]
    headers = {
        "User-Agent": user_agent,
        "Accept": random.choice(accept_headers),
        "Accept-Language": random.choice(accept_languages)
    }
    if not url.startswith("https://") and not url.startswith("http://"):
        url = "https://" + url
    response = None
    for _ in range(attempts):
        try:
            response = requests.get(url, proxies=proxy, headers=headers, params=params)
            if response.status_code == target_status_code:
                return response
            if is_cloudflare_blocked(response):
                raise Exception("URL BLOCKED")
        except Exception as e:
            print("Error in request: " + str(e))
    return response