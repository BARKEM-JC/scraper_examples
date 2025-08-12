import logging
import os
import scrapy
from scrapy.linkextractors import LinkExtractor
from scrapy.http import TextResponse, Response, HtmlResponse
import json
from urllib.parse import urlparse


class YellowPagesSpider(scrapy.Spider):
    name = "yellowpages"
    allowed_domains = ["yellowpages.com.au"]
    start_urls = ["https://www.yellowpages.com.au/sitemap"]

    custom_settings = {
        'DEPTH_LIMIT': 1000,
        'HTTPCACHE_ENABLED': True,
        'HTTPCACHE_EXPIRATION_SECS': 0,
        'HTTPCACHE_DIR': "linkscache",
        'HTTPCACHE_IGNORE_HTTP_CODES': [504, 400, 403, 404, 422, 429, 500, 502, 503],
        'HTTPCACHE_STORAGE': "scrapy.extensions.httpcache.FilesystemCacheStorage",
    }

    def __init__(self, output_file='urls.txt', **kwargs):
        super().__init__(**kwargs)
        self.output_file = output_file
        self.seen_categories = set()
        self.visited_urls = set()

        # Load existing categories from output file if it exists
        self._load_existing_categories()

    def _load_existing_categories(self):
        """Load existing categories from the output file to avoid duplicates"""
        if os.path.exists(self.output_file):
            try:
                with open(self.output_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        category = line.strip()
                        if category:
                            self.seen_categories.add(category)
                self.logger.info(f"Loaded {len(self.seen_categories)} existing categories")
            except Exception as e:
                self.logger.error(f"Error reading output file: {e}")

    def parse(self, response: Response):
        """Main parsing method for the spider"""
        # Skip if not HTML or if already visited
        if response.url in self.visited_urls:
            self.logger.debug(f"Already visited: {response.url}")
            return

        self.visited_urls.add(response.url)

        # Process only HTML responses
        if not self._is_valid_response(response):
            return

        try:
            # Extract all links containing '/see/'
            extractor = LinkExtractor(allow=r'/see/')
            links = extractor.extract_links(response)

            for link in links:
                url = link.url

                # Process the category if it's a '/see/' URL
                category = self._extract_category(url)
                if category and category not in self.seen_categories:
                    self._save_category(category)

                # Only follow the link if we haven't visited it yet
                if url not in self.visited_urls:
                    yield scrapy.Request(
                        url=url,
                        callback=self.parse,
                        meta={'dont_redirect': True, 'handle_httpstatus_list': [301, 302]}
                    )

        except Exception as e:
            self.logger.error(f"Error processing {response.url}: {e}")

    def _is_valid_response(self, response):
        """Check if the response is valid for processing"""
        # Skip JSON responses
        try:
            content_type = response.headers.get('Content-Type', b'').decode('utf-8', errors='ignore')
            if content_type.startswith('application/json'):
                self.logger.info(f"Skipping JSON response from {response.url}")
                return False

            # Try parsing as JSON to catch unmarked JSON responses
            try:
                json.loads(response.text)
                self.logger.info(f"Detected unmarked JSON data from {response.url}, skipping")
                return False
            except (json.JSONDecodeError, AttributeError):
                pass

            # Ensure we have an HTML response
            if not isinstance(response, HtmlResponse):
                if isinstance(response, TextResponse):
                    self.logger.warning(f"Non-HTML response from {response.url}")
                    return False
                else:
                    self.logger.warning(f"Unknown response type: {type(response)} from {response.url}")
                    return False

            return True
        except Exception as e:
            self.logger.error(f"Error validating response from {response.url}: {e}")
            return False

    def _extract_category(self, url):
        """Extract the category from a URL with the pattern /see/category"""
        try:
            # More robust URL parsing
            path = urlparse(url).path
            if '/see/' in path:
                category = path.split('/see/', 1)[1].strip('/')
                return category
        except Exception as e:
            self.logger.error(f"Failed to extract category from URL {url}: {e}")
        return None

    def _save_category(self, category):
        """Save a new category to the output file and add to seen set"""
        try:
            self.logger.info(f"Found new category: {category}")
            self.seen_categories.add(category)
            with open(self.output_file, 'a', encoding='utf-8') as f:
                f.write(category + '\n')
        except Exception as e:
            self.logger.error(f"Failed to save category {category}: {e}")