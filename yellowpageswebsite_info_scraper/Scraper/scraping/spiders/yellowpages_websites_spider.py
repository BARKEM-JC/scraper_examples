import logging
import os
import scrapy
from scrapy.http import Response


class YellowPagesSpider(scrapy.Spider):
    name = "yellowpages_websites"
    allowed_domains = ["yellowpages.com.au"]
    start_urls = []
    output_file = 'yellowpages_websites.txt'

    def __init__(self, *args, **kwargs):
        super(YellowPagesSpider, self).__init__(*args, **kwargs)
        self.load_input_urls()

    def load_input_urls(self):
        # Build start_urls dynamically from urls.txt
        input_file = 'urls.txt'
        if not os.path.exists(input_file):
            self.logger.error(f"Input file {input_file} not found! Please create it with one search term per line.")
            return

        try:
            with open(input_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self.start_urls.append(f"https://www.yellowpages.com.au/find/{line}/gold-coast")

            if not self.start_urls:
                self.logger.warning("No valid URLs found in the input file. Spider will not crawl anything.")
        except Exception as e:
            self.logger.error(f"Failed to read input URLs: {e}")

    custom_settings = {
        'DEPTH_LIMIT': 15,
        'HTTPCACHE_ENABLED': True,
        'HTTPCACHE_EXPIRATION_SECS': 0,
        'HTTPCACHE_DIR': "websitescache",
        'HTTPCACHE_IGNORE_HTTP_CODES': [504, 400, 402, 401, 403, 404, 422, 429, 500, 502, 503],
        'HTTPCACHE_STORAGE': "scrapy.extensions.httpcache.FilesystemCacheStorage",
    }

    def start_requests(self):
        if not self.start_urls:
            self.logger.error("No start URLs available. Spider will exit.")
            return

        self.logger.info(f"Starting to crawl {len(self.start_urls)} Yellow Pages search URLs")
        for url in self.start_urls:
            yield scrapy.Request(url=url, callback=self.parse)

    def parse(self, response: Response):
        self.logger.info(f"Processing: {response.url}")

        # Extract business website links with both XPath patterns for redundancy
        website_links = response.xpath('//a[span[contains(text(), "View Website")]]/@href').getall()

        # Backup method if the primary XPath doesn't work
        if not website_links:
            website_links = response.css('a.contact-website::attr(href)').getall()

        # Another backup using broader matching
        if not website_links:
            website_links = response.xpath(
                '//a[contains(@class, "website") or contains(@title, "website")]/@href').getall()

        # Process and save any found links
        if website_links:
            # Clean up website links if needed
            clean_links = [link for link in website_links if link.startswith('http')]

            self.logger.info(f"Found {len(clean_links)} website links on page")

            # Write all links at once to reduce file operations
            if clean_links:
                # First read all existing URLs to check for duplicates
                existing_urls = set()
                try:
                    with open(self.output_file, 'r', encoding='utf-8') as f:
                        existing_urls = set(line.strip() for line in f)
                except FileNotFoundError:
                    pass  # File doesn't exist yet, which is fine

                # Now append only new URLs
                with open(self.output_file, 'a', encoding='utf-8') as f:
                    for url in clean_links:
                        if url not in existing_urls:
                            f.write(url + '\n')
                            existing_urls.add(url)  # Update the set to prevent duplicates in this batch

        else:
            self.logger.warning(f"No website links found on page: {response.url}")

        # Look for pagination links
        next_page = response.xpath('//a[span[contains(text(), "Next")]]/@href').get()

        # Try alternative next page selectors if the first one fails
        if not next_page:
            next_page = response.css('a.nextLink::attr(href)').get()

        if next_page:
            self.logger.info(f"Following next page: {next_page}")
            yield response.follow(next_page, callback=self.parse)
        else:
            self.logger.info(f"No more pages found for: {response.url}")

    def closed(self, reason):
        self.logger.info(f"Spider closed: {reason}")
        self.logger.info(f"Results saved to {self.output_file}")