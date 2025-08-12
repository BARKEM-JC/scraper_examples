import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from utils import Requester
from ContactEnumerator import enumerate_contact_pages
from FireCrawler import crawl
from GOOGLE_Businesses import collect_all_businesses
from utils.ExtractEmail import extract_emails
from Sitemap import get_sitemap
import country_converter as coco
from utils.ProxyGenerator import dict_proxy
from dotenv import load_dotenv
load_dotenv()

def main():
    parser = argparse.ArgumentParser(description="Extract business contact emails by radius from a center suburb")
    parser.add_argument('--suburb', required=True, help='The center suburb')
    parser.add_argument('--country', required=True, help='The country the suburb is located in')
    parser.add_argument('--radius', required=True, help='Total radius in KM')
    parser.add_argument('--budget', required=True, help='Total budget in USD')
    parser.add_argument('--proxy-city', required=False, help='A city in the country that is valid with OxyLabs proxies')

    args = parser.parse_args()
    code = coco.convert(names=args.country, to='ISO2').lower()
    if not code:
        print("Invalid country, maybe it's spelt differently?. ABORTING")
        exit()

    with open("contact_paths.json", "r") as f:
        contact_paths = json.load(f)

    proxy = dict_proxy(code)
    businesses = collect_all_businesses(args.suburb, args.country, args.radius, args.budget)
    for business in businesses:
        business['emails'] = []
        sitemap = get_sitemap(business['website'], proxy)
        if not sitemap:
            emails, contact_pages_no_emails = enumerate_contact_pages(business['website'], proxy)
            if emails:
                business['emails'] = emails
            continue
        response = Requester.get(business['website'], proxy)
        if response.status_code == 200:
            content = response.text
            emails = extract_emails(content)
            if emails:
                business['emails'].extend(emails)
        found_contact_paths = []
        for site in sitemap:
            for path in contact_paths:
                if path in site:
                    found_contact_paths.append(site)
        for site in found_contact_paths:
            response = Requester.get(site, proxy)
            if response.status_code == 200:
                content = response.text
                emails = extract_emails(content)
                if emails:
                    business['emails'].extend(emails)

    RATE_LIMIT = 10  # 10 requests per minute
    INTERVAL = 60 / RATE_LIMIT  # 6 seconds between requests

    lock = threading.Lock()
    last_call_time = [0.0]  # shared among threads

    def rate_limited_crawl(business):
        if business['emails']:
            return

        with lock:
            now = time.time()
            wait_time = INTERVAL - (now - last_call_time[0])
            if wait_time > 0:
                time.sleep(wait_time)
            last_call_time[0] = time.time()

        business['emails'] = crawl(business['website'] + "/*")

    with ThreadPoolExecutor(max_workers=5) as executor:
        executor.map(rate_limited_crawl, businesses)

if __name__ == '__main__':
    main()