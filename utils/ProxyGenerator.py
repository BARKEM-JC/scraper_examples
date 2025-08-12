import random
import os
from dotenv import load_dotenv
load_dotenv()

def _proxy_generator(country_code: str = None, city: str = None, session_time: int = None):
    proxy_str = f"customer-{os.getenv('OXYLABS_USERNAME')}"
    if country_code:
        proxy_str += "-cc-" + country_code
    if city:
        proxy_str += "-city-" + city
    if session_time:
        proxy_str += "-sessid-" + str(random.randint(1000000000, 9999999999)) + "-sesstime-" + str(session_time)
    proxy_str += f":{os.getenv('OXYLABS_PASSWORD')}@pr.oxylabs.io:7777"
    return proxy_str

def direct_proxy(country_code: str = None, city: str = None, session_time: int = None):
    return _proxy_generator(country_code, city, session_time)

def dict_proxy(country_code: str = None, city: str = None, session_time: int = None, socks5: bool = False):
    proxy_url = _proxy_generator(country_code, city, session_time)
    proxy = {
        'http': proxy_url,
        'https': proxy_url
    }
    if socks5:
        proxy['socks5'] = proxy_url
    return proxy