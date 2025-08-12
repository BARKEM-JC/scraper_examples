import csv
import math
import time
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

import os
import json
import subprocess
from typing import List


def run_spider_in_window(spider_name: str, urls: List[str], worker_id: int):
    """Run spider in a separate command window and wait for completion"""
    # Extract domains from URLs
    domains = [url.replace('https://', '').replace('http://', '') for url in urls]

    # Ensure URLs have proper format
    formatted_urls = []
    for url in urls:
        if not url.startswith('http'):
            formatted_urls.append(f"https://{url}")
        else:
            formatted_urls.append(url)

    # Encode as environment variables
    urls_env = json.dumps(formatted_urls)
    domains_env = json.dumps(domains)

    # Build the command using environment variables
    activate_cmd = f"call \"{os.path.join(os.environ.get('VIRTUAL_ENV', ''), 'Scripts', 'activate')}\""
    scrapy_cmd = f"set SPIDER_URLS={urls_env} && set SPIDER_DOMAINS={domains_env} && scrapy crawl {spider_name}"

    # Add pause to keep window open
    cmd_string = f"title Worker {worker_id} && {activate_cmd} && {scrapy_cmd} && echo. && echo Finished! && pause"

    # Start the process in a new window
    process = subprocess.Popen(
        f"start cmd /k \"{cmd_string}\"",
        shell=True
    )

    return process

def run_spider(spider_name: str, urls: List[str]):
    """Run spider directly using Scrapy's API"""
    process = CrawlerProcess(get_project_settings())
    process.crawl(spider_name,
                  start_urls=[f"https://{url}" for url in urls],
                  allowed_domains=urls)
    process.start()


def distribute_urls(urls: List[str], num_workers: int) -> List[List[str]]:
    """Distribute URLs evenly across workers"""
    chunk_size = math.ceil(len(urls) / num_workers)
    return [urls[i:i + chunk_size] for i in range(0, len(urls), chunk_size)]


if __name__ == "__main__":
    spider_name = 'website_contact'

    start_urls = []
    with open(r"C:\Working\Scraper\Simple\business_websites.csv", "r") as f:
        data = list(csv.DictReader(f))
        for d in data:
            if d['is_small'] == True:
                continue
            start_urls.append(d['url'])

    num_workers = 4
    batch_size = 100  # URLs per worker batch

    # First distribute into large batches
    large_batches = distribute_urls(start_urls, len(start_urls) // batch_size + 1)

    # Process each large batch with worker pool
    for batch_num, large_batch in enumerate(large_batches, 1):
        print(f"Processing batch {batch_num}/{len(large_batches)}")

        # Distribute current batch across workers
        worker_chunks = distribute_urls(large_batch, num_workers)

        for worker_num, chunk in enumerate(worker_chunks, 1):
            run_spider_in_window(spider_name, chunk, worker_num)

        count = len(worker_chunks)
        while count > 0:
            for i in range(len(worker_chunks)):
                try:
                    # This checks if a window with our title still exists
                    tasklist = subprocess.check_output(
                        f'tasklist /FI "WINDOWTITLE eq Worker {i}"',
                        shell=True
                    ).decode()
                    if f"Worker {i}" not in tasklist:
                        count -= 1
                except subprocess.CalledProcessError:
                   continue
            time.sleep(5)  # Check every 5 seconds

    """
    
    processes = []
        for worker_num, chunk in enumerate(worker_chunks, 1):
            p = Process(target=run_spider,
                        args=(spider_name, chunk))
            p.start()
            processes.append(p)

        # Wait for current batch to complete
        for p in processes:
            p.join()
    """

