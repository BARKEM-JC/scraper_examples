import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings
import Requester
from AI.Crawler import crawl
from Scraper.scraping.spiders import website_contact_spider
from Scraper.scraping.spiders.website_contact_spider import WebsiteEmailSpider
from Simple.ExtractContactInfo import extract_contact_info
from ProxyGenerator import dict_proxy
import csv

def save(website_data):
    with open('business_data.json', 'w') as f:
        f.write(website_data)

def main():
    with open("business_websites.csv", mode='r', encoding='utf-8') as file:
        website_data = list(csv.DictReader(file))

    website_data = [website_data[0]]

    urls_to_scan = ["abcbuilders.net.au"]
    #for business in website_data:
    #   urls_to_scan.append(business['url'])
    if urls_to_scan:
        website_email_spider.run_spider(urls_to_scan)


if __name__ == '__main__':
    main()