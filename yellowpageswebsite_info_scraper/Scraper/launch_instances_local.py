import csv
import multiprocessing
import os
from urllib.parse import urlparse
import json
from multiprocessing import Process
from pathlib import Path
import subprocess

SPIDER_NAME = "website_contact"
VENV_ACTIVATE = "C:\\Working\\Scraper\\.venv\\Scripts\\activate.bat"

def run_spider(batch_file):
    # Build full command to run scrapy with activated virtual env
    command = f'start cmd /k "{VENV_ACTIVATE} && scrapy crawl {SPIDER_NAME} -a batch_file={batch_file}"'
    subprocess.Popen(command, shell=True)


if __name__ == '__main__':
    WORKERS = 20  # Set how many parallel workers you want

    multiprocessing.freeze_support()
    # Parameters
    TEMP_DIR = Path("temp_batches")
    # Create temp dir for JSON batches
    TEMP_DIR.mkdir(exist_ok=True)
    #for file in os.listdir(TEMP_DIR):
    #    if os.path.exists(file):
     #       os.remove(file)
    #if os.path.exists(TEMP_DIR):
    #    os.remove(TEMP_DIR)

    urls = []

    def normalize_url(url):
        """Normalize URL for comparison by removing scheme, www, and trailing slashes"""
        if not url:
            return ''
        url = url.lower().strip()
        if not url.startswith(('http://', 'https://')):
            url = 'http://' + url  # Add scheme for proper parsing
        parsed = urlparse(url)
        domain = parsed.netloc.replace('www.', '')
        return domain.strip('/')

    # Read existing contacts
    with open(r"C:\Working\Scraper\Scraper\business_contacts.csv", "r", encoding='utf-8') as f:
        existing_contacts = {normalize_url(row['Website']) for row in csv.DictReader(f) if row.get('Website')}

    # Read websites to process
    with open(r"C:\Working\Scraper\Simple\business_websites.csv", "r", encoding='utf-8') as f:
        data = list(csv.DictReader(f))

    for d in data:
        # Skip small businesses
        if d.get('is_small', '').lower() == 'true':
            continue

        # Normalize URL
        url = normalize_url(d.get('url', ''))
        if not url:  # Skip if no URL
            continue

        # Only add if not already in business_contacts.csv
        if url not in existing_contacts:
            urls.append(f"https://{url}")  # Let the site handle www vs non-www
        else:
            print(f"START URL EXISTS, SKIPPING: {url}")


    import math

    # Calculate batch size based on number of workers
    batch_size = math.ceil(len(urls) / WORKERS)

    # Split into batches
    batches = [urls[i:i+batch_size] for i in range(0, len(urls), batch_size)]

    # Write batches and launch spiders
    processes = []

    for i, batch in enumerate(batches):
        batch_path = TEMP_DIR / f"batch_{i}.json"
        with open(batch_path, "w") as f:
            json.dump(batch, f)

        p = Process(target=run_spider, args=(str(batch_path),))
        p.start()
        processes.append(p)

    # Wait for all to complete
    for p in processes:
        p.join()

    #for i in range(WORKERS):
    #    file = os.path.join(TEMP_DIR, f"batch_{i}.json")
    #    if os.path.exists(file):
    #        os.remove(file)
    #    else:
    #        print(f"Skipping deletion, file not found: {file}")