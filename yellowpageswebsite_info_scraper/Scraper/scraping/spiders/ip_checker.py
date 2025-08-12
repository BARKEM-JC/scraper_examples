import scrapy
import json

class IPCheckerSpider(scrapy.Spider):
    name = 'ip_checker'
    start_urls = ['https://httpbin.io/ip']  # or http://httpbin.org/ip

    custom_settings = {
        'HTTPCACHE_ENABLED': False,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def parse(self, response):
        data = json.loads(response.text)
        yield {
            'your_ip': data.get('origin'),
            'user_agent': response.request.headers.get('User-Agent', b'').decode('utf-8'),
            'proxy_used': response.meta.get('proxy')  # Shows proxy if used
        }
