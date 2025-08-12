import scrapy
from urllib.parse import urljoin
class YellowPagesSpider(scrapy.Spider):
    name = "yellowpages"
    allowed_domains = ["yellowpages.com.au"]
    start_urls = ["https://www.yellowpages.com.au/sitemap"]

    def parse(self, response):
        # Extract all links
        links = response.css('a::attr(href)').getall()

        for link in links:
            absolute_url = urljoin(response.url, link)
            # Check if the link matches the desired pattern
            if absolute_url.startswith("https://www.yellowpages.com.au/find/"):
                yield {'url': absolute_url}
            else:
                # Continue to follow links to find more matches
                yield scrapy.Request(absolute_url, callback=self.parse)
