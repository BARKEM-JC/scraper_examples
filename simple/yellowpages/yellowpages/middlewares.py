import os

from fake_useragent import UserAgent
from dotenv import load_dotenv
load_dotenv()

class SingleProxyMiddleware:
    # Define your proxy URL
    proxy = f'https://customer-{os.getenv("OXYLABS_USERNAME")}-cc-au:{os.getenv("OXYLABS_PASSWORD")}@pr.oxylabs.io:7777'

    def process_request(self, request, spider):
        # Set the proxy for both HTTP and HTTPS requests
        request.meta['proxy'] = self.proxy

class RandomUserAgentMiddleware:
    def __init__(self):
        self.ua = UserAgent()

    def process_request(self, request, spider):
        # Set a random User-Agent for each request
        user_agent = self.ua.random
        request.headers['User-Agent'] = user_agent
