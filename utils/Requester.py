import random
import requests
from fake_useragent import UserAgent

import ProxyGenerator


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
    response = None
    for _ in range(attempts):
        try:
            response = requests.get(url, proxies=proxy, headers=headers, params=params)
            #response = requests.get(url, proxies=proxy)
            if response.status_code == target_status_code:
                return response
        except Exception as e:
            print("Error in request: " + str(e))
    return response