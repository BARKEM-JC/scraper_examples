import datetime
import tldextract
from scrapy.downloadermiddlewares.robotstxt import RobotsTxtMiddleware
from fake_useragent import UserAgent
from urllib.parse import unquote
import re
import json
from urllib.parse import urlparse
from scrapy.exceptions import IgnoreRequest

from scrapy.utils.request import fingerprint
from twisted.internet.error import DNSLookupError, TCPTimedOutError


class BlockUrlsMiddleware:
    def __init__(self):
        # Gold Coast suburbs exception list
        self.allowed_locations = [
            "advancetown", "alberton", "arundel", "ashmore",
            "beechmont", "benobble", "benowa", "biddaddaba", "biggera waters", "bilinga",
            "birnam", "bonogin", "boyland", "broadbeach", "bundall", "burleigh heads",
            "burleigh waters", "canungra", "carrara", "cedar creek", "chevron island",
            "clagiraba", "clear island waters", "coolangatta", "coombabah", "currumbin",
            "currumbin waters", "currumbin valley", "eagle heights", "elanora", "gaven",
            "gilberton", "gilston", "guanaba", "helensvale", "highland park", "hollywell",
            "hope island", "illanbah", "isle of capri", "jacobs well", "kingsholme",
            "kirra", "labrador", "lamington", "lower beechmont", "luscombe", "main beach",
            "maudsland", "mermaid beach", "mermaid waters", "merrimac", "miami",
            "molendinar", "mount nathan", "mount tamborine", "mudgeeraba", "natural bridge",
            "nerang", "neranwood", "nobbys beach", "norwell", "numinbah valley", "ormeau",
            "oxenford", "pacific pines", "palm beach", "paradise point", "parkwood",
            "pimpama", "reedy creek", "robina", "runaway bay", "sanctuary cove",
            "southport", "springbrook", "stephens", "surfers paradise", "tabragalba",
            "tallai", "tallebudgera", "the spit", "tugun", "varsity lakes", "willowvale",
            "witheren", "wongawallan", "wonglepong", "worongary", "yatala",
            "qld", "gold-coast", "goldcoast"
        ]

        # Patterns that always block regardless of location
        self.block_patterns = [
            "medical", "doctor", "health-record", "radiology", "authentication", "authorization",
            "medicare", "patient", "government", "military", "wp-login", "wp-admin", "admin.php",
            "cybersecurity", "family-practice", "familypractice", "clinic", "facebook.com", "instagram.com", "twitter.com", "youtube.com", "/nz/", "cancer",
            "emergencies", "prescription", "emergency", "/testimonial", "/electrician", "/plumber", ".gov", "therapy", ".qps", "prostate", "police", "government",
            "haematology", "oncology", '/blog', '/Blog', '/howto', '/post', '/posts', '?Index=', '?index=', 'hospital', '/DocumentDownload', '/FormBuilder/',
            '?item=', '?page=', '?prefn1=' '.exe', '/categories', '/suppliers', '/supplier', '/products', '/product', '/branding', '/stores', '/store',
            '/shop', '/toys', '/games', '/for-sale', '/forsale', '/selling', 'commbank', 'westpac', '.jpg', '.jpeg', '.png', '.svg', '.ico', '.min.js', '.js', '.min',
            '/?popup', '/articles', '/article', '/docs', '/doc', 'cpanel', 'wp-', '.php', '/api', 'microsoft.com', 'google.com', '?hybrid='
            '/colour-experts/',
        ]

        self.anti_block_patterns = [
            'faq-s', 'faq', 'about', 'contact', 
  "c-us",
  "info",
  "help",
  "about",
  "touch",
  "sayhi",
  "contct",
  "contac",
  "aboutus",
  "connect",
  "gethelp",
  "contato",
  "support",
  "reachus",
  "contact",
  "location",
  "locations",
  "feedback",
  "email-us",
  "about_us",
  "helpdesk",
  "about-us",
  "contacts",
  "contacto",
  "reach-us",
  "contactus",
  "enquiries",
  "say-hello",
  "cntact-us",
  "cotact-us",
  "inquiries",
  "contactez",
  "lets-talk",
  "help-desk",
  "contactit",
  "reach-out",
  "contct-us",
  "contat-us",
  "contactme",
  "lets-chat",
  "need-help",
  "contact_us",
  "cotact-us1",
  "talk-to-us",
  "us-contact",
  "contattaci",
        ]

    @staticmethod
    def is_contact_url(url):
        contact_keywords = [
            # General Contact Terms
            'contact',
            'connect',
            'reach[-_]?out',
            'get[-_]?in[-_]?touch',
            'say[-_]?hello',
            'say[-_]?hi',
            'email[-_]?us',
            'message[-_]?us',
            'send[-_]?us[-_]?a[-_]?message',
            'drop[-_]?us[-_]?a[-_]?line',
            'write[-_]?to[-_]?us',
            'talk[-_]?to[-_]?us',
            'call[-_]?us',
            'phone[-_]?us',
            'reach[-_]?us',
            'find[-_]?us',
            'how[-_]?to[-_]?contact',
            'contact[-_]?form',
            'support[-_]?form',
            'feedback',
            'questions',
            'inquir(?:y|ies)',
            'enquir(?:y|ies)',
            'help',
            'support',
            'customer[-_]?support',
            'helpdesk',
            'faq',
            'ask[-_]?us',
            'have[-_]?a[-_]?question',
            'need[-_]?help',
            'technical[-_]?support',
            'admin[-_]?contact',
            'webmaster',
            'press[-_]?contact',
            'media[-_]?inquiries',

            # Sponsorship & Partnership
            'sponsor',
            'sponsorship',
            'partner',
            'partnership',
            'collaborat(?:e|ion)',
            'work[-_]?with[-_]?us',
            'advertising',
            'advertise',
            'brand[-_]?opportunities',
            'brand[-_]?partnership',
            'business[-_]?inquiries',
            'b2b',
            'affiliate',
            'affiliates',
            'joint[-_]?venture',
            'invest',
            'investment',
            'investor[-_]?relations',
            'backers',
            'donate',
            'donations',
            'funding',
            'fundraising',
            'become[-_]?a[-_]?partner',
            'become[-_]?a[-_]?sponsor',
            'join[-_]?as[-_]?a[-_]?partner',
            'join[-_]?as[-_]?a[-_]?sponsor',
            'sponsor[-_]?us',
            'support[-_]?us',
            'promote',
            'promotion',
            'brand[-_]?deals',
            'brand[-_]?collaboration',
            'corporate[-_]?partnership',
            'corporate[-_]?sponsorship',
            'community[-_]?partners',
            'strategic[-_]?partners',
        ]

        contact_pattern = r'(' + '|'.join(contact_keywords) + r')'
        contact_path_regex = re.compile(contact_pattern, re.IGNORECASE)

        # Search the entire URL (not just match from start)
        match = contact_path_regex.search(url.lower())
        return bool(match)

    def process_request(self, request, spider):
        url_lower = unquote(request.url).lower()  # Decode URL-encoded characters

        #if self.is_contact_url(url_lower):
        #    return None

        # First check for absolute blocks
        is_valid = False
        for pattern in self.block_patterns:
            if pattern[0] == '?':
                for anti_pattern in self.anti_block_patterns:
                    if pattern + anti_pattern in url_lower:
                        is_valid = True
        if not is_valid:
            if any(pattern in url_lower for pattern in self.block_patterns):
                raise IgnoreRequest(f"Blocked URL containing forbidden pattern: {request.url}")

        def _extract_location_from_url(url):
            """
            Comprehensive location extraction from URLs handling:
            - /location/NAME
            - /locations/NAME
            - /place/NAME
            - ?location=NAME
            - &location=NAME
            - ?locations[]=NAME
            - /index.php?location=NAME
            - /search?q=NAME&near=LOCATION
            - /branch/NAME
            - /branches/NAME
            """
            url = unquote(url).lower()
            patterns = [
                # Path-style patterns
                r'/(?:location|locations|place|branch|branches|office|offices)[\/=]([^\/&\?]+)',
                r'/(?:store|stores)\-(.+?)(?:/|$|\?|&)',
                r'/in\-([^\/&\?]+)',
                r'/near\-([^\/&\?]+)',

                # Query parameter patterns
                r'[&\?](?:location|locations|near|region|city|suburb|place|branch|q)=([^&]+)',
                r'[&\?]search.*?near=([^&]+)',
                r'[&\?]address=([^&]+)',

                # Special cases
                r'/find\-a\-([^\/&\?]+)',
                r'/our\-locations/([^\/&\?]+)'
            ]

            for pattern in patterns:
                matches = re.findall(pattern, url)
                if matches:
                    # Clean the match
                    location = matches[0]
                    location = re.sub(r'[\+\-_]', ' ', location)  # Convert separators to spaces
                    location = re.sub(r'\.(html|php|aspx?)$', '', location)  # Remove file extensions
                    return location.strip()

            return None

        location = _extract_location_from_url(request.url)

        if location:
            # Check if location is allowed
            if not any(allowed_loc in location for allowed_loc in self.allowed_locations):
                raise IgnoreRequest(f"Blocked restricted location URL: {request.url} (location: {location})")

        url_lower = unquote(request.url).lower()

        # Allow contact paths at any depth
        #if any(contact_path in url_lower for contact_path in self.contact_paths):
        #    return None

        # Block if too deep and not a contact path
        if len(url_lower.split('/')) > 5:
            raise IgnoreRequest(f"Blocked deep URL: {request.url}")

        return None


class RandomUserAgentMiddleware:
    def __init__(self):
        self.ua = UserAgent()

    def process_request(self, request, spider):
        random_user_agent = self.ua.random
        request.headers['User-Agent'] = random_user_agent
        #request.headers['Connection'] = 'close' # Prevents session persistence
        #request.headers['x-oxylabs-force-headers'] = '1' # Oxylabs header


class CustomProxyMiddleware(object):
    def __init__(self):
        self.proxy = None

    def process_request(self, request, spider):
        if "proxy" not in request.meta:
            request.meta["proxy"] = self.get_proxy(spider.crawler)
            #request.headers['Connection'] = 'close'  # Prevents session persistence
            #request.meta['dont_retry'] = True
            #request.headers['X-ZenRows-No-Cache'] = 'true'  # Bypass cache

    def get_proxy(self, crawler):
        self.proxy = crawler.settings.get("CHEAP_PROXY_ADDRESS")
        return self.proxy


class SkipCachedResponsesMiddleware:
    def process_request(self, request, spider):
        if not request.meta.get('force_fetch', False):
            parsed_url = urlparse(request.url)
            if parsed_url.path not in ('', '/'):  # Only check paths, not root
                fp = fingerprint(request)
                if spider.crawler.stats.get_value(f'httpcache/hit/{fp}'):
                    raise IgnoreRequest(f"Skipping cached path: {request.url}")


class ErrorLoggerMiddleware:
    def __init__(self):
        self.dead_links_file = 'dead_links.json'
        self.server_errors_file = 'server_errors.json'
        self.cloudfare_errors_file = 'cloudfare_errors.json'

        # Initialize files if they don't exist
        for fname in [self.dead_links_file, self.server_errors_file, self.cloudfare_errors_file]:
            try:
                with open(fname, 'x', encoding='utf-8') as f:
                    json.dump([], f)
            except FileExistsError:
                pass

    def process_response(self, request, response, spider):
        cloudfare_errors = [520, 521, 522, 523, 524]
        status = response.status

        # Skip path URLs regardless of robots.txt setting
        parsed = urlparse(request.url)

        # FIRST check for Cloudflare errors - these should take priority
        if status in cloudfare_errors:
            domain = self._get_base_domain(request.url)
            spider.logger.info(f"Cloudflare protected domain: {domain} (HTTP {status})")
            self._add_to_file(domain, status, self.cloudfare_errors_file)
            raise response

        # Only process if we've exhausted retries
        if request.meta.get('retry_times', 0) >= spider.settings.getint('RETRY_TIMES') - 1:
            domain = self._get_base_domain(request.url)

            # Check if this is a robots.txt request
            is_robots_txt = parsed.path.endswith('/robots.txt') or '/robots.txt' in parsed.path

            # Handle different error cases
            if status in [403, 404, 410, 418, 451]:  # Dead links
                if is_robots_txt and spider.settings.getbool('ROBOTSTXT_OBEY'):
                    spider.logger.info(f"no robots.txt: {domain}")
                elif not is_robots_txt:
                    spider.logger.info(f"Dead domain: {domain} (HTTP {status})")
                    self._add_to_file(domain, status, self.dead_links_file)
                    raise IgnoreRequest()
            elif status in [500, 502, 503, 504]:  # Server errors
                if is_robots_txt and spider.settings.getbool('ROBOTSTXT_OBEY'):
                    spider.logger.warning(f"Domain temporarily unavailable (robots.txt error): {domain}")
                else:
                    spider.logger.warning(f"Server error domain: {domain} (HTTP {status})")
                self._add_to_file(domain, status, self.server_errors_file)
                raise IgnoreRequest()
            elif status in cloudfare_errors:  # Cloudflare errors
                spider.logger.info(f"Cloudflare protected domain: {domain} (HTTP {status})")
                self._add_to_file(domain, status, self.cloudfare_errors_file)
                raise IgnoreRequest()
        return response

    def _get_base_domain(self, url):
        """Extract base domain (e.g., 'example.com.au') without subdomains or paths"""
        extracted = tldextract.extract(url)
        if not extracted.suffix:  # Handle invalid URLs
            parsed = urlparse(url)
            netloc = parsed.netloc.replace('www.', '').split(':')[0]
            return netloc.split('.')[-2] + '.' + netloc.split('.')[-1] if '.' in netloc else netloc
        return f"{extracted.domain}.{extracted.suffix}"  # Returns 'example.com.au'

    def _add_to_file(self, domain, status, filename):
        """Atomically update JSON file with new entry"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except:
            data = []

        # Avoid duplicates
        if not any(entry['domain'] == domain for entry in data):
            data.append({
                'domain': domain,
                'status': status,
                'timestamp': datetime.datetime.now().isoformat()
            })

            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)


class LenientRobotsTxtMiddleware(RobotsTxtMiddleware):
    """
    Custom robots.txt middleware that allows crawling to continue even if:
    - robots.txt is missing (404)
    - there's a timeout or DNS failure
    - the server returns a 5xx error
    - any exception occurs during parsing
    """

    def __init__(self, crawler):
        super().__init__(crawler)
        self._failed_domains = set()
        self.dead_links_file = 'dead_links.json'
        self.server_errors_file = 'server_errors.json'
        self.cloudfare_errors_file = 'cloudfare_errors.json'
        # Initialize files if they don't exist
        for fname in [self.dead_links_file, self.server_errors_file, self.cloudfare_errors_file]:
            try:
                with open(fname, 'x', encoding='utf-8') as f:
                    json.dump([], f)
            except FileExistsError:
                pass

    def _get_base_domain(self, url):
        """Extract base domain (e.g., 'example.com.au') without subdomains or paths"""
        extracted = tldextract.extract(url)
        if not extracted.suffix:  # Handle invalid URLs
            parsed = urlparse(url)
            netloc = parsed.netloc.replace('www.', '').split(':')[0]
            return netloc.split('.')[-2] + '.' + netloc.split('.')[-1] if '.' in netloc else netloc
        return f"{extracted.domain}.{extracted.suffix}"  # Returns 'example.com.au'

    def _add_to_file(self, domain, status, filename):
        """Atomically update JSON file with new entry"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except:
            data = []

        # Avoid duplicates
        if not any(entry['domain'] == domain for entry in data):
            data.append({
                'domain': domain,
                'status': status,
                'timestamp': datetime.datetime.now().isoformat()
            })

            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)

    def _domain_key(self, request):
        parsed = urlparse(request.url)
        return parsed.netloc

    def process_request(self, request, spider):
        try:
            super().process_request(request, spider)
        except IgnoreRequest:
            raise

    def process_response(self, request, response, spider):
        #if request.meta.get('retry_times', 0) >= spider.settings.getint('RETRY_TIMES'):
        cloudfare_errors = [520, 521, 522, 523, 524]
        status = response.status
        if status in cloudfare_errors:
            self._add_to_file(self._domain_key(request), status, self.cloudfare_errors_file)
        return response

    def process_exception(self, request, exception, spider):
        domain = self._domain_key(request)
        if not domain:
            return

        if isinstance(exception, (TimeoutError, DNSLookupError, TCPTimedOutError)):
            spider.logger.warning(
                f"Robots.txt request failed for {domain} due to timeout/DNS error: {exception}. Continuing crawl."
            )
            self._failed_domains.add(domain)
            return request  # Retry the request or allow it

        return None  # Pass other exceptions to default handlers