import csv
import json
import logging
import re
import time
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable

import scrapy
import tldextract
from scrapy import Request
from scrapy.linkextractors import LinkExtractor
from scrapy.spiders import CrawlSpider, Rule
from urllib.parse import urlparse

from tqdm import tqdm

allowed_locations = [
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

block_patterns = [
    "medical", "doctor", "health-record", "radiology", "authentication", "authorization",
    "medicare", "patient", "government", "military", "wp-login", "wp-admin", "admin.php",
    "cybersecurity", "family-practice", "clinic", "instagram", "twitter", "youtube", "/nz/", "cancer",
    "emergencies", "prescription", "emergency", "/testimonial", "/electrician", "/plumber", ".gov", "therapy", ".qps", "prostate", "facebook", "police", "government",
    "haematology", "oncology", '/blog', '/Blog', '/howto', '/post', '/posts', '/?Index='
]
COMMON_NON_BUSINESS_WORDS = [
    # General website components
    'home', 'index', 'main', 'default', 'www', 'http', 'https', 'com', 'org', 'net',
    'gallery', 'image', 'photo', 'picture', 'img', 'media', 'assets', 'static', 'files',
    'blog', 'news', 'article', 'post', 'story', 'feed', 'rss',
    'page', 'view', 'category', 'tag', 'archive', 'search', 'result', 'sitemap',
    'contact', 'about', 'team', 'careers', 'privacy', 'terms', 'policy', 'disclaimer',
    'login', 'signin', 'register', 'account', 'profile', 'user', 'admin', 'dashboard',
    'shop', 'cart', 'checkout', 'product', 'item', 'store', 'wishlist', 'compare',

    # Common verbs/actions
    'submit', 'send', 'upload', 'download', 'share', 'like', 'comment', 'rate',

    # Generic content
    'content', 'text', 'video', 'audio', 'document', 'pdf', 'file', 'resource',

    # Date/time related
    'today', 'now', 'event', 'calendar', 'schedule', 'time', 'date',

    # Technical terms
    'api', 'ajax', 'json', 'xml', 'css', 'js', 'script', 'font', 'style', 'widget',

    # Navigation
    'next', 'previous', 'first', 'last', 'back', 'forward', 'up', 'down',

    # Size/color
    'small', 'medium', 'large', 'xlarge', 'red', 'blue', 'green', 'color',

    # Miscellaneous
    'free', 'new', 'old', 'good', 'best', 'top', 'hot', 'popular', 'recent'
]
# Penalize common non-name words
non_name_words = [
    'com', 'au', 'default web site page', 'hotel', 'locksmiths', 'locksmith', 'contact 2 — .',
    'general 1 — .', 'contact-us', 'contact', 'contact us'

    'court', 'hire', 'booking', 'schedule', 'reservation', 'timeslot',

    # Basic website/page terms
    'home', 'page', 'welcome', 'index', 'main', 'site', 'website', 'webpage',

    # Content sections
    'blog', 'news', 'articles', 'posts', 'forum', 'discussion', 'comments',

    # User interaction
    'contact', 'about', 'help', 'support', 'faq', 'feedback', 'search',
    'login', 'logout', 'signin', 'signout', 'signup', 'register', 'account',
    'profile', 'settings', 'dashboard', 'admin', 'administrator',

    # E-commerce/transactions
    'shop', 'store', 'cart', 'checkout', 'payment', 'purchase', 'order',
    'pricing', 'subscribe', 'membership',

    # Legal/institutional
    'court', 'legal', 'terms', 'privacy', 'policy', 'disclaimer', 'license',

    # Generic page elements
    'header', 'footer', 'menu', 'navigation', 'sidebar', 'widget', 'button',

    # Media/content types
    'image', 'photo', 'video', 'gallery', 'media', 'download', 'file',

    # Technical terms
    'api', 'rss', 'xml', 'json', 'feed', 'sitemap', 'robots', 'status',

    # Common subdomains/directories
    'www', 'http', 'https', 'mail', 'ftp', 'cgi-bin',

    # Miscellaneous
    'test', 'demo', 'example', 'temp', 'tmp', 'comingsoon', '404'
] + block_patterns + allowed_locations + COMMON_NON_BUSINESS_WORDS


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


def load_error_domains(error_file):
    """Load domains from error JSON file"""
    try:
        with open(error_file, 'r', encoding='utf-8') as f:
            return {entry['domain'] for entry in json.load(f)}
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


class WebsiteContactSpider(CrawlSpider):
    name = 'website_contact'

    # Will be populated from file
    start_urls = []
    allowed_domains = []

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

    # Compile the final regex pattern from keyword list
    contact_pattern = r'(' + '|'.join(contact_keywords) + r')'

    email_pattern = re.compile(
        r'(?:mailto:)?'  # Optional mailto:
        r'[a-zA-Z0-9._%+-]+'  # Local part
        r'(?:\+[a-zA-Z0-9._%+-]+)?'  # Optional tag
        r'@'
        r'(?:[a-zA-Z0-9-]+\.)+'  # Subdomains
        r'(?:com|org|net|gov|edu|mil|int|'
        r'biz|info|mobi|name|pro|aero|'
        r'com\.au|org\.au|net\.au|edu\.au|gov\.au|asn\.au|id\.au|csiro\.au|act\.au|nsw\.au|nt\.au|qld\.au|sa\.au|tas\.au|vic\.au|wa\.au|'
        r'[a-z]{2,63})'
        r'\b',
        re.IGNORECASE
    )

    address_pattern = re.compile(
        r'(?<!\w)(?:\b(?:unit|suite|shop)\s*\d+[,\s]*)?'  # Optional unit/suite/shop
        r'\d+\s+[a-zA-Z]+(?:\s+[a-zA-Z]+)*\s+'  # Street number and name
        r'(?:road|rd|street|st|avenue|ave|drive|dr|lane|ln|way|wy|court|ct|place|pl|terrace|tce|highway|hwy|boulevard|blvd)\b'  # Street type
        r'(?:[,\s]+(?:[a-zA-Z]+(?:\s+[a-zA-Z]+)*))?'  # Additional location info
        r'[,\s]+(?:[a-zA-Z]+(?:\s+[a-zA-Z]+)*'  # Suburb
        r'(?:[,\s]+(?:nsw|vic|qld|sa|wa|tas|nt|act))?'  # Optional state
        r'[,\s]+\d{4})\b',  # Postcode + word boundary
        re.IGNORECASE
    )

    phone_pattern = re.compile(
        r'(?:\+?61[\s-]?|\(?0\)?[\s-]?)'  # +61 or (0)
        r'(?:\(?[2-47]\d\)?|5[0-689]|13\d{2}|1800|800)'  # Area codes with optional parens
        r'(?:[\s-]?)'
        r'(\d{3,4})'
        r'(?:[\s-]?)'
        r'(\d{3,4})\b',
        re.IGNORECASE
    )

    @classmethod
    def update_settings(cls, settings):
        super().update_settings(settings)

        # Safely copy and update middlewares
        global_middlewares = dict(settings.get('DOWNLOADER_MIDDLEWARES') or {})
        #global_middlewares['scraping.middlewares.SkipCachedResponsesMiddleware'] = 300
        #settings.set('DOWNLOADER_MIDDLEWARES', global_middlewares, priority='spider')

        # Set spider-specific custom settings
        custom_settings = {
            #'LOG_LEVEL': 'DEBUG',
            'ROBOTSTXT_OBEY': True,
            'CONCURRENT_REQUESTS': 16,
            'CONCURRENT_REQUESTS_PER_DOMAIN': 8,
            'DOWNLOAD_DELAY': 0.5,
            'DEPTH_LIMIT': 3,
            'HTTPCACHE_DIR': 'websitecontactcache',
            'ITEM_PIPELINES': {
                'scraping.pipelines.DuplicateBusinessPipeline': 300,
                'scraping.pipelines.CSVExportPipeline': 500,
            },
            'AUTOTHROTTLE_ENABLED': True,
            'AUTOTHROTTLE_START_DELAY': 0.5,
            'AUTOTHROTTLE_MAX_DELAY': 30,
            'AUTOTHROTTLE_TARGET_CONCURRENCY': 8,
            'DEPTH_PRIORITY': 1,
            'SCHEDULER_DISK_QUEUE': 'scrapy.squeues.PickleFifoDiskQueue',
            'SCHEDULER_MEMORY_QUEUE': 'scrapy.squeues.FifoMemoryQueue',
        }
        for key, value in custom_settings.items():
            settings.set(key, value, priority='spider')

    def __init__(self, batch_file=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if batch_file:
            with open(batch_file, 'r') as f:
                self.start_urls = json.load(f)
        else:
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
                if (url not in existing_contacts):
                    self.start_urls.append(f"https://{url}")  # Let the site handle www vs non-www
                    # self.allowed_domains.append(url)
                else:
                    print(f"START URL EXISTS, SKIPPING: {url}")

    rules = (
        Rule(LinkExtractor(
            allow_domains=allowed_domains,
            allow=[contact_pattern],
            deny=(r'login', r'signup', r'register', r'checkout'),
        ), callback='parse_page', follow=True),
    )

    def parse_start_url(self, response):
        self.logger.info(f"Processing start URL: {response.url}")
        yield from self.parse_page(response)

    def parse_page(self, response):
        structured_info = {}
        text_info = {}
        cleaned_info = {}
        business_name = ""
        text_content = ""
        content_type = None
        business_details = {}
        social_media = {}
        business_hours = {}
        phones = {}
        emails = {}
        domain = ""
        url = ""

        try:
            self.logger.info(f"Processing URL: {response.url}")
            url = response.url
            domain = urlparse(url).netloc

            raw_content_type = response.headers.get('Content-Type')
            if raw_content_type is None:
                content_type = ''
            else:
                try:
                    content_type = raw_content_type.decode('utf-8').lower()
                except Exception as e:
                    self.logger.warning(f"Failed to decode Content-Type header: {raw_content_type} — {e}")
                    content_type = ''

            # Handle JSON responses
            if 'application/json' in content_type:
                try:
                    json_data = json.loads(response.text)
                    business_name = self._extract_business_name_from_json(json_data)
                    if business_name:
                        if isinstance(business_name, str):
                            business_name = ' '.join(business_name.strip().split())
                        if isinstance(business_name, (tuple, list)):
                            business_name = ' '.join(str(part) for part in business_name if part)
                    #self.logger.info(business_name + f" is {type(business_name)}")
                    if not business_name or len(business_name) == 1 or business_name.lower() in non_name_words:
                        business_name = domain.replace('www.', '')
                    # Process JSON data similarly to HTML but with JSON-specific extraction
                    yield from self._process_json_response(response, json_data)
                    return
                except json.JSONDecodeError:
                    self.logger.warning(f"Failed to parse JSON from {response.url}")
                    text_content = response.text

            # Handle ASPX/PHP responses (treat as HTML if they return HTML content)
            elif any(x in content_type for x in ['text/html', 'application/xhtml+xml']):
                # Existing HTML processing logic
                text_content = ' '.join(response.xpath('//body//text()').getall())
                business_name = self._extract_business_name_from_html(response)
            # For other content types, just extract text
            else:
                text_content = response.text
                business_name = None

            if response.selector.type == 'html':
                structured_info = self.extract_structured_contact_info(response)


            if text_content and isinstance(text_content, (tuple, list)):
                text_content = ''.join(text_content)

            # Then extract from raw text with enhanced processing
            if text_content:
                text_info = self.extract_from_text_elements(text_content)

            # Combine results
            emails = set(structured_info.get('emails', [])) | set(text_info.get('emails', []))
            phones = set(structured_info.get('phones', [])) | set(text_info.get('phones', []))

            try:
                business_details = self.extract_business_details(response)
                social_media = self.extract_social_media(response)
                business_hours = self.extract_business_hours(response)
            except Exception as e:
                self.logger.warning(f"Failed extracting specifics from html: {e}")

            if business_name:
                if isinstance(business_name, str):
                    business_name = ' '.join(business_name.strip().split())
                if isinstance(business_name, (tuple, list)):
                    business_name = ' '.join(str(part) for part in business_name if part)
            #self.logger.info(business_name + f" is {type(business_name)}")

            # Fallback to domain name if we couldn't find a business name
            if not business_name or len(business_name) == 1 or business_name.lower() in non_name_words:
                business_name = domain.replace('www.', '')

            addresses = set()
            temp_addresses = set()
            temp_addresses.update(structured_info.get('addresses', []))
            if text_content and isinstance(text_content, str):
                emails.update(set(self.email_pattern.findall(text_content)))
                phones.update(set(self.phone_pattern.findall(text_content)))
                temp_addresses.update(set(self.address_pattern.findall(text_content)))
            else:
                self.logger.warning(f"{response.url} has returned a non string text_content?")
            for addr in temp_addresses:
                if self._is_likely_address(addr):
                    addresses.add(addr)

            if emails or phones or addresses:
                # Clean contact info
                cleaned_info = self.clean_contact_info({
                    'emails': emails,
                    'phones': phones,
                    'addresses': addresses
                })

                item = {
                    'business_name': business_name,
                    'emails': list(cleaned_info['emails']),
                    'phones': list(cleaned_info['phones']),
                    'addresses': list(cleaned_info['addresses']),
                    'source_url': domain,
                    'found_on_pages': [url],
                    'categories': business_details.get('categories', []),
                    'description': business_details.get('description', '').replace("\n", " ").strip(),
                    'year_established': business_details.get('year_established', ''),
                    'business_hours': business_hours,
                    'social_media': social_media,
                    'extraction_method': 'structured' if structured_info else 'regex',
                    'confidence_score': 90 if structured_info else 70,
                    'verified': False,
                    'discovery_date': datetime.now().isoformat()
                }

                yield item
        except Exception as e:
                self.logger.error(f"Parse error on {response.url}: {str(e)}")
                # Optionally save problematic URLs for later inspection
                with open('parse_errors.txt', 'a') as f:
                    f.write(f"{response.url}\t{str(e)}\n")
                return  # Skip this page but continue the spider

    def _extract_business_name_from_html(self, response):
        """Extract business name from HTML response using comprehensive methods"""
        name_candidates = defaultdict(int)
        base_domain = ""
        extracted = tldextract.extract(response.url)
        domain = extracted.domain
        if not domain:
            domain = response.url.split('/')[2]  # Extract domain for similarity comparison
            base_domain = '.'.join(domain.split('.')[-2:])  # Get base domain (e.g., 'example.com')
        else:
            name = re.sub(r'[^a-z0-9]', ' ', domain.lower())
            base_domain = ' '.join(word.capitalize() for word in name.split() if word)

        # Helper function to clean and add candidates
        def add_candidate(candidate):
            if not candidate or not isinstance(candidate, str):
                return

            # Basic cleaning
            candidate = candidate.strip()
            # Remove everything after separators (but keep first part)
            for sep in ['|', '-', '–', '—', '•', '·', '>', '::', ':']:
                candidate = candidate.split(sep)[0].strip()
            # Remove common suffixes and prefixes
            for suffix in ['Inc', 'LLC', 'Ltd', 'Corp', '©', '®', '...', '...']:
                candidate = re.sub(rf'\b{suffix}\b\.?\s*', '', candidate, flags=re.IGNORECASE)
            # Remove email addresses, phone numbers
            candidate = re.sub(r'\S+@\S+', '', candidate)
            candidate = re.sub(r'[\+\d\-\(\)\s]{7,}', '', candidate)
            # Remove excessive whitespace
            candidate = ' '.join(candidate.split())

            # More strict validation checks
            if (len(candidate) >= 3 and
                    not candidate.lower().startswith(('http', 'www')) and
                    not re.match(r'^\d+$', candidate) and
                    not re.match(r'^[\W_]+$', candidate) and
                    not any(sep in candidate for sep in ['/', '\\', '|'])):
                name_candidates[candidate] += 1

        # 1. Try meta tags (priority sources)
        meta_selectors = [
            'meta[property="og:site_name"]::attr(content)',
            'meta[name="application-name"]::attr(content)',
            'meta[property="og:title"]::attr(content)',
            'meta[name="title"]::attr(content)',
            'meta[name="apple-mobile-web-app-title"]::attr(content)',
        ]
        for selector in meta_selectors:
            raw = response.css(selector).get()
            if raw and len(raw.strip()) >= 3 and not re.search(
                    r'\b(home|about|page|template|wordpress|elementor)\b', raw.lower()):
                return raw

        # 2. Try schema.org markup
        schema_selectors = [
            '[itemtype*="schema.org/Organization"] [itemprop="name"]::text',
            '[itemtype*="schema.org/WebSite"] [itemprop="name"]::text',
            '[itemtype*="schema.org/LocalBusiness"] [itemprop="name"]::text',
        ]
        for selector in schema_selectors:
            result = response.css(selector).get()
            if result:
                return result

        # 3. Try title tag (with special handling for website builders)
        title = response.css('title::text').get()
        if title:
            parts = []
            if " | " in title:  # Common in many CMS
                parts = [p.strip() for p in title.split(" | ")]
            elif " - " in title:  # Common in WordPress/Elementor
                parts = [p.strip() for p in title.split(" - ")]
            if parts:
                return " ".join(parts)
            else:
                return title

        # 4. Try copyright text (often contains business name)
        copyright_text = response.xpath('//text()[contains(., "©") or contains(., "Copyright")]').get()
        patterns_to_remove = [
            r'(?:all\s+rights\s+reserved|\.?\s*®?|\.?\s*™?)\.?$',
            r'\s*sponsored\s+by\s+.+$',
            r'\s*presented\s+by\s+.+$',
            r'^[\s,.;]+|[\s,.;]+$',
            r'\b(?:inc|ltd|llc|pty|plc|co)\.?\b',
        ]
        extraction_patterns = [
            r'(?:©|Copyright\s*(?:©)?)\s*(?:[12]\d{3}[\s\-–—]*(?:to|until|\-|–|—)?\s*[12]\d{3}\s*)?([^©]+?)\s*(?:[12]\d{3})?\s*[.,;]?',
            r'©\s*(?:[12]\d{3}\s*)?([^,©]+?)\s*(?:[,;]\s*|\band\b\s*)?(?:all\s+rights\s+reserved|®|™)?',
            r'Copyright\s+([^©]+?)\s*(?:[12]\d{3})?',
            r'\([cC]\)\s*([^©]+?)\s*(?:[12]\d{3})?',
        ]
        if copyright_text:
            for pattern in extraction_patterns:
                match = re.search(pattern, copyright_text, re.IGNORECASE)
                if match:
                    extracted = match.group(1).strip()
                    for cleanup_pattern in patterns_to_remove:
                        extracted = re.sub(cleanup_pattern, '', extracted, flags=re.IGNORECASE).strip()
                    extracted = re.sub(r'\b(?:and|by|the)\b', '', extracted, flags=re.IGNORECASE).strip()
                    extracted = re.sub(r'^[\s,.;]+|[\s,.;]+$', '', extracted)
                    if len(extracted) >= 3 and not extracted.isdigit():
                        return extracted

        # 5. Try common header elements and logo elements
        header_selectors = [
            'h1::text',
            '.logo img::attr(alt)',
            '[class*="logo"]::text',
            '[class*="brand"]::text',
            '[id*="logo"]::text',
            '[class*="business-name"]::text',
            '[class*="company-name"]::text',
            '[class*="site-title"]::text',
            '.navbar-brand::text',
            'header [class*="title"]::text',
            'footer [class*="copyright"]::text'
        ]
        for selector in header_selectors:
            elements = response.css(selector).getall()
            for element in elements:
                add_candidate(element)

        # 6. Try Wix/Elementor specific selectors
        builder_selectors = [
            '#comp-.*?label::text',
            '[data-testid=".*?title"]::text',
            '[data-elementor-type="header"] .elementor-heading-title::text',
            '[id^="hs_cos_wrapper_name_"]::text',
            '.wix-header-title::text',
            '.squarespace-branding::text'
        ]
        for selector in builder_selectors:
            try:
                elements = response.css(selector).getall()
                for element in elements:
                    add_candidate(element)
            except:
                continue

        # If we have candidates after exact checks, score them
        if name_candidates:
            def score_name(name):
                score = 0

                # Domain similarity scoring (most important)
                similarity = self.calculate_domain_similarity(name, base_domain)
                score += similarity * 1.5  # Increase weight of domain similarity

                # Length scoring - adjust to prefer names between 5-25 chars
                length = len(name)
                if 5 <= length <= 25:
                    score += 10  # Sweet spot for business names
                elif 3 <= length < 5 or 25 < length <= 30:
                    score += 5  # Still good but not ideal
                elif length > 30:
                    score -= (length - 30) * 0.5  # More gradual penalty

                # Word count scoring - prefer 1-3 words
                words = name.split()
                word_count = len(words)
                if 1 <= word_count <= 3:
                    score += 15 - (word_count * 2)  # 13 points for 1 word, 11 for 2, 9 for 3
                elif word_count == 4:
                    score += 5  # Still reasonable
                else:
                    score -= (word_count - 4) * 3  # Steeper penalty for many words

                # Capitalization pattern (prefer proper casing)
                if name == name.title() or all(w[0].isupper() for w in words if w):
                    score += 12  # Increase proper casing importance
                elif name[0].isupper():
                    score += 6  # At least starts with capital

                # Keyword presence (business indicators) with position weighting
                business_keywords = [
                    'sport', 'sports', 'indoor', 'outdoor', 'recreation', 'fitness',
                    'center', 'centre', 'arena', 'facility', 'club', 'academy',

                    # Business entity types
                    'company', 'co', 'corporation', 'corp', 'incorporated', 'inc',
                    'limited', 'ltd', 'llc', 'lp', 'plc', 'holdings', 'ventures',
                    'group', 'enterprise', 'industries', 'partners', 'associates',

                    # Business functions
                    'solutions', 'services', 'systems', 'tech', 'technology', 'digital',
                    'consulting', 'consultants', 'advisory', 'capital', 'financial', 'fund',
                    'management', 'mgmt', 'investments', 'properties', 'realty', 'equity',
                    'logistics', 'operations', 'trading', 'commerce', 'business',

                    # Professional services
                    'law', 'legal', 'accounting', 'finance', 'tax', 'audit', 'engineering',
                    'architects', 'design', 'creative', 'media', 'marketing', 'advertising',
                    'communications', 'public relations', 'pr', 'hr', 'recruiting',

                    # Tech/IT related
                    'software', 'hardware', 'networks', 'data', 'analytics', 'cloud',
                    'cyber', 'security', 'ai', 'blockchain', 'devops', 'web', 'mobile',

                    # Industry specific
                    'healthcare', 'medical', 'pharma', 'biotech', 'energy', 'power',
                    'construction', 'manufacturing', 'automotive', 'aviation', 'maritime',
                    'retail', 'fashion', 'hospitality', 'restaurant', 'food', 'beverage',

                    # Organizational descriptors
                    'global', 'international', 'worldwide', 'national', 'federal', 'state',
                    'institute', 'institution', 'foundation', 'alliance', 'association',
                    'federation', 'coalition', 'council', 'society', 'organization',

                    # Miscellaneous business terms
                    'premium', 'elite', 'executive', 'professional', 'premier', 'prime',
                    'innovations', 'dynamics', 'strategies', 'resources', 'supply',
                    'academy', 'university', 'college', 'school', 'institute'
                ]

                # Split name into words and check positions
                words = name.lower().split()
                first_word = words[0] if words else ''
                last_word = words[-1] if words else ''

                for kw in business_keywords:
                    kw_pattern = rf'\b{kw}\b'
                    if re.search(kw_pattern, name.lower()):
                        # Base score for any match
                        score += 2

                        # Additional points for first/last position
                        if re.fullmatch(kw_pattern, first_word):
                            score += 10  # Strong indicator when first word
                        if re.fullmatch(kw_pattern, last_word):
                            score += 10  # Strong indicator when last word

                        # Small bonus if it's both first and last (single-word business names)
                        if re.fullmatch(kw_pattern, first_word) and re.fullmatch(kw_pattern, last_word):
                            score += 2

                total_penalty = 0
                for word in non_name_words:
                    # Find all whole-word matches (case insensitive)
                    matches = re.findall(rf'\b{word}\b', name.lower())
                    count = len(matches)

                    if count > 0:
                        # Base penalty for each occurrence
                        total_penalty += count * 2

                        # Additional penalty for multiple occurrences
                        if count > 1:
                            total_penalty += count * 2  # Extra 1 point per duplicate

                        # Extra penalty if found at start/end
                        words_in_name = name.lower().split()
                        if words_in_name and (words_in_name[0] == word or words_in_name[-1] == word):
                            total_penalty += 8  # Extra penalty for position

                score -= total_penalty

                # Frequency bonus - more occurrences likely mean more important
                score += name_candidates[name] * 3  # Triple the occurrence weight

                return min(score, 100)

            scored_candidates = [(name, score_name(name) + name_candidates[name], name_candidates[name]) for name in
                                name_candidates]
            scored_candidates.sort(key=lambda x: (-x[1], -x[2], len(x[0])))

            business_name = None
            if scored_candidates:
                top_candidate, top_score, top_occurrences = scored_candidates[0]
                self.logger.info(f"Top Candidate: {top_candidate} with score: {top_score}")
                if top_score >= 65:
                    business_name = top_candidate
                elif top_score >= 40 and top_occurrences >= 3:
                    business_name = top_candidate
                elif top_score >= 35:
                    similarity = self.calculate_domain_similarity(top_candidate, base_domain)
                    self.logger.info(f"Top Candidate similarity: {similarity}")
                    if similarity > 60:
                        business_name = top_candidate

            if business_name:
                business_name = ' '.join(business_name.strip().split())
                return business_name

        # Final fallback to domain-based name
        return base_domain

    def calculate_domain_similarity(self, name, domain):
        """Calculate similarity between name and domain with sports/venue awareness"""
        name_lower = name.lower().strip()
        domain_lower = domain.lower()

        tld = [
            'com', 'net', 'org', 'io', 'gov', 'edu', 'mil', 'biz', 'info', 'name',
            'pro', 'xyz', 'tech', 'online', 'site', 'store', 'shop', 'blog', 'app',
            'dev', 'cloud', 'ai', 'io', 'tv', 'me', 'us', 'uk', 'ca', 'au', 'nz',
            'in', 'jp', 'de', 'fr', 'it', 'es', 'br', 'cn', 'ru', 'eu', 'ch', 'se',
            # North America
            'us', 'ca', 'mx',

            # Europe
            'uk', 'de', 'fr', 'it', 'es', 'nl', 'pl', 'se', 'ch', 'at', 'be', 'dk',
            'fi', 'gr', 'ie', 'no', 'pt', 'ro', 'tr', 'ua',

            # Asia-Pacific
            'au', 'nz', 'in', 'jp', 'cn', 'kr', 'sg', 'hk', 'my', 'th', 'vn', 'ph',
            'id', 'tw', 'pk', 'bd', 'lk', 'np',

            # Middle East & Africa
            'ae', 'sa', 'il', 'za', 'eg', 'ng', 'ke', 'ma', 'dz', 'tn',

            # Latin America
            'br', 'ar', 'cl', 'co', 'pe', 've', 'ec', 'cr', 'do', 'pa', 'uy', 'py',

            'com.au', 'net.au', 'org.au', 'edu.au', 'gov.au',  # Australia
            'co.uk', 'org.uk', 'me.uk', 'gov.uk',  # UK
            'co.nz', 'net.nz', 'org.nz',  # New Zealand
            'co.jp', 'ne.jp', 'or.jp',  # Japan
            'com.br', 'net.br', 'org.br',  # Brazil
            'com.sg', 'org.sg',  # Singapore
            # Add others as needed
        ]

        # Enhanced domain parts processing
        domain_parts = [
            part for part in
            domain_lower.replace('www.', '').split('.')
            if part and len(part) > 2 and not part in tld
        ]

        # Special handling for location indicators
        location_indicators = [
            # General Queensland/Regional Terms
            'qld', 'queensland', 'brisbane', 'sunshine coast', 'gold coast',
            'gc', 'goldcoast', 'cairns', 'townsville', 'toowoomba',
            'ipswich', 'logan', 'rockhampton', 'mackay', 'bundaberg',
            'hervey bay', 'gladstone', 'maryborough', 'sunshine',
            'tweed', 'byron', 'moreton bay', 'redland', 'redcliffe',
            'noosa', 'maroochydore', 'southport', 'surfers paradise',
            'broadbeach', 'ashmore', 'robina', 'nerang', 'coomera',
            'palm beach', 'burleigh', 'mudgeeraba', 'tugun', 'currumbin',
            'capalaba', 'wynnum', 'manly', 'cleveland',
            # Other notable suburbs/regions
            'fortitude valley', 'south brisbane', 'west end', 'new farm',
            'bowen hills', 'springfield', 'north lakes', 'morayfield',
            'caloundra', 'kawana', 'buderim', 'mooloolaba',
            'port douglas', 'airlie beach', 'whitsundays', 'yeppoon',
            'kingaroy', 'gympie', 'warwick', 'dalby',
            # Islands/Coastal Areas
            'stradbroke', 'moreton island', 'fraser island', 'magnetic island',
            'hayman island', 'hamilton island', 'daydream island',
            # Brisbane Suburbs
            'chermside', 'indooroopilly', 'kenmore', 'milton', 'paddington',
            'toowong', 'woolloongabba', 'kelvin grove', 'carindale', 'mt gravatt',
            'eight mile plains', 'rochedale', 'wishart', 'sunnybank', 'acacia ridge',
            'algester', 'oxley', 'sherwood', 'corinda', 'jindalee',
            # Gold Coast & Surrounds
            'coolangatta', 'kirra', 'bilinga', 'tallebudgera', 'elanora',
            'palm beach', 'burleigh heads', 'varsity lakes', 'ormeau', 'yatala',
            'hope island', 'paradise point', 'hollywood', 'biggera waters',
            'labrador', 'main beach', 'broadwater', 'runaway bay',
            # Sunshine Coast & Hinterland
            'maleny', 'montville', 'mapleton', 'nambour', 'buderim',
            'mooloolah', 'beerwah', 'caloundra west', 'pelican waters',
            'kings beach', 'buddina', 'mountain creek', 'sippy downs',
            # Far North QLD
            'smithfield', 'trinity beach', 'port douglas', 'mossman', 'daintree',
            'mission beach', 'tully', 'innisfail', 'yungaburra', 'malanda',
            # Outback/Regional
            'longreach', 'winton', 'charleville', 'mt isa', 'cloncurry',
            'barcaldine', 'blackall', 'roma', 'chinchilla', 'mundubbera',
            # Coastal & Tourist Spots
            '1770', 'agnes water', 'airlie', 'hamilton', 'heron island',
            'lady elliot', 'fitzroy island', 'green island', 'dunk island',
            'bedarra', 'hinchinbrook', 'bribie', 'north stradbroke',
            'south stradbroke', 'tangalooma', 'bribie island', 'moreton bay islands'
        ]

        business_type_indicators = [
            # General Sports/Facility Terms
            'sport', 'sports', 'indoor', 'venue', 'center', 'centre',
            'arena', 'facility', 'complex', 'club', 'academy', 'stadium',
            'field', 'court', 'pitch', 'hall', 'dome', 'park',
            # Specific Sports
            'soccer', 'football', 'basketball', 'netball', 'tennis',
            'badminton', 'volleyball', 'cricket', 'hockey', 'rugby',
            'squash', 'gymnastics', 'athletics', 'boxing', 'mma',
            'martial arts', 'jiu jitsu', 'taekwondo', 'karate',
            'futsal', 'swimming', 'pool', 'skate', 'skating',
            'climbing', 'bouldering', 'parkour', 'trampoline',
            'gym', 'fitness', 'crossfit', 'training', 'esports',
            # Activity-Based
            'laser tag', 'paintball', 'archery', 'bowling', 'dodgeball',
            'go-kart', 'karting', 'ninja', 'obstacle', 'adventure',
            'recreation', 'leisure', 'play', 'fun', 'games',
            # Misc
            'multisport', 'elite', 'performance', 'community', 'youth',
            'junior', 'senior', 'amateur', 'professional', 'league',
            # Niche Sports
            'pickleball', 'handball', 'water polo', 'lacrosse', 'ultimate frisbee',
            'softball', 'baseball', 'table tennis', 'ping pong', 'racquetball',
            'inline hockey', 'floorball', 'korfball', 'sepak takraw',
            'afl', 'aussie rules', 'touch football', 'gridiron', 'cheerleading',
            # Training & Performance
            'high performance', 'strength', 'conditioning', 'speed', 'agility',
            'rehab', 'rehabilitation', 'physio', 'physiotherapy', 'sports medicine',
            'coaching', 'elite training', 'youth development', 'talent academy',
            # Alternative Activities
            'virtual reality', 'vr gaming', 'axe throwing', 'escape room',
            'indoor golf', 'simulator', 'batting cages', 'shooting range',
            'airsoft', 'arcade', 'indoor playground', 'soft play',
            'trampolining', 'jump park', 'inflatable', 'bounce',
            # Facility Features
            'multi-court', 'synthetic turf', 'hardcourt', 'sprung floor',
            'floodlit', 'air-conditioned', 'membership', 'drop-in',
            'canteen', 'pro shop', 'changerooms', 'spectator seating',
            # Event-Related
            'tournament', 'competition', 'clinic', 'workshop', 'holiday program',
            'birthday parties', 'corporate events', 'team building', 'school sport',
            'community hub', 'local league', 'social sports', 'casual play',
            # Legal & Financial Services
            'law', 'legal', 'solicitor', 'barrister', 'attorney',
            'accounting', 'accountant', 'audit', 'tax', 'bookkeeping',
            'financial planning', 'wealth management', 'insurance', 'broker',
            'mortgage', 'loan', 'finance', 'investment', 'stockbroker',

            # Consulting & Professional Services
            'consulting', 'consultant', 'management', 'strategy', 'advisory',
            'engineering', 'architect', 'architecture', 'design', 'urban planning',
            'project management', 'risk assessment', 'compliance', 'safety',

            # Medical & Healthcare
            'medical', 'clinic', 'hospital', 'dental', 'pharmacy',
            'physiotherapy', 'chiropractic', 'optometry', 'psychology',
            'healthcare', 'aged care', 'disability', 'rehabilitation',

            # Real Estate & Property
            'real estate', 'property', 'development', 'construction', 'building',
            'renovation', 'architecture', 'surveying', 'valuation', 'leasing',

            # IT & Tech Services
            'software', 'development', 'cybersecurity', 'IT', 'tech',
            'cloud', 'data', 'analytics', 'AI', 'machine learning',
            'web design', 'hosting', 'telecommunications', 'network',

            # Education & Training
            'training', 'education', 'university', 'college', 'school',
            'vocational', 'TAFE', 'tutoring', 'professional development',

            # Government & Public Services
            'government', 'council', 'public service', 'defence', 'police',
            'emergency', 'fire', 'ambulance', 'community services',

            # Manufacturing & Production
            'manufacturing', 'factory', 'production', 'assembly', 'processing',
            'textiles', 'machinery', 'equipment', 'steel', 'metalwork',
            'plastics', 'chemical', 'printing', 'packaging',

            # Mining & Resources
            'mining', 'resources', 'oil', 'gas', 'energy',
            'exploration', 'drilling', 'quarry', 'extraction',

            # Agriculture & Farming
            'agriculture', 'farming', 'livestock', 'dairy', 'poultry',
            'horticulture', 'fisheries', 'aquaculture', 'agribusiness',

            # Construction & Trades
            'construction', 'builder', 'carpentry', 'plumbing', 'electrical',
            'roofing', 'painting', 'landscaping', 'concreting', 'scaffolding',

            # Transport & Logistics
            'transport', 'logistics', 'freight', 'shipping', 'trucking',
            'warehousing', 'storage', 'distribution', 'supply chain',

            # Waste & Environmental Services
            'waste', 'recycling', 'environmental', 'sustainability', 'clean energy',
            'solar', 'wind', 'water treatment', 'pollution control',

            # Retail & Shopping
            'retail', 'store', 'shop', 'supermarket', 'grocer',
            'fashion', 'apparel', 'footwear', 'jewellery', 'electronics',
            'hardware', 'furniture', 'homewares', 'pharmacy', 'convenience',

            # Food & Beverage
            'restaurant', 'cafe', 'bakery', 'butcher', 'seafood',
            'takeaway', 'fast food', 'pub', 'bar', 'brewery',
            'winery', 'distillery', 'coffee', 'catering',

            # Accommodation & Tourism
            'hotel', 'motel', 'resort', 'hostel', 'accommodation',
            'tourism', 'travel', 'tour', 'caravan', 'camping',

            # Automotive & Machinery
            'car', 'automotive', 'dealership', 'mechanic', 'tyre',
            'servicing', 'panel beating', 'truck', 'heavy machinery',
            'marine', 'boating', 'aviation',

            # Media & Advertising
            'media', 'advertising', 'marketing', 'PR', 'public relations',
            'digital marketing', 'social media', 'content creation', 'publishing',
            'journalism', 'broadcasting', 'film', 'television', 'radio',

            # Creative Arts & Design
            'design', 'graphic design', 'interior design', 'fashion design',
            'photography', 'videography', 'animation', 'illustration',
            'music', 'recording', 'studio', 'art', 'gallery',

            # Events & Entertainment
            'events', 'event management', 'wedding', 'entertainment',
            'talent agency', 'production', 'festival', 'exhibition',
        ]

        # Base score starts at 20 (not 0) to give all candidates a chance
        score = 20

        # Direct domain matches (highest confidence)
        combined_domain = ''.join(domain_parts)
        name_no_spaces = ''.join(name_lower.split())

        # Exact match gives maximum points immediately
        if combined_domain == name_no_spaces:
            return 100

        # Very strong similarity
        if combined_domain in name_no_spaces or name_no_spaces in combined_domain:
            score += 50

        # 1. Location Matching (Max: 30 points)
        location_score = 0
        for loc in location_indicators:
            if loc in name_lower:
                # Base location match
                location_score += 5
                # Bonus if also in domain
                if any(loc in part for part in domain_parts):
                    location_score += 10
        score += min(location_score, 30)  # Cap location contribution

        # 2. Business Type Matching (Max: 30 points)
        business_score = 0
        for biz_type in business_type_indicators:
            if biz_type in name_lower:
                # Base business type match
                business_score += 5
                # Bonus if also in domain
                if any(biz_type in part for part in domain_parts):
                    business_score += 10
        score += min(business_score, 30)  # Cap business contribution

        # 3. Domain Structure Analysis (Max: 40 points)
        domain_structure_score = 0

        # Exact domain matches (high confidence)
        if len(domain_parts) > 1:
            combined_domain = ' '.join(domain_parts)
            if combined_domain in name_lower or name_lower in combined_domain:
                domain_structure_score += 40  # Max points for perfect match
            else:
                # Partial domain part matches
                meaningful_parts = [p for p in domain_parts if len(p) > 3]
                for part in meaningful_parts:
                    if part in name_lower:
                        domain_structure_score += 8  # 8 points per matching part

        score += min(domain_structure_score, 40)

        # 4. Fuzzy Matching (Max: 20 points)
        fuzzy_score = 0
        best_ratio = 0
        for part in domain_parts:
            if len(part) > 3:
                ratio = SequenceMatcher(None, name_lower, part).ratio()
                # Boost for business terms
                if any(biz in part for biz in business_type_indicators):
                    ratio = min(ratio * 1.2, 1.0)
                best_ratio = max(best_ratio, ratio)

        fuzzy_score = int(best_ratio * 20)  # Convert ratio to 0-20 points
        score += fuzzy_score

        # Ensure score doesn't exceed 100
        return min(score, 100)

    def _extract_business_name_from_json(self, json_data):
        """Extract business name from JSON data with comprehensive fallback logic.
        Returns the highest scoring candidate after evaluating all possibilities."""

        if not json_data or not isinstance(json_data, (dict, list)):
            return None

        # Common JSON keys that might contain business name (ordered by priority)
        name_keys = [
            'legalName', 'businessName', 'companyName', 'organizationName',
            'name', 'title', 'business_name', 'company', 'site_name', 'organization',
            'brand', 'tradingName', 'dba', 'doingBusinessAs', 'enterpriseName',
            'shopName', 'storeName', 'brandName', 'publisher', 'author'
        ]

        # Additional patterns to look for in nested structures
        nested_patterns = [
            'business.name', 'organization.name', 'company.legalName',
            'data.company.name', 'result.businessName', 'entity.name',
            'props.pageProps.company.name', 'settings.business.name',
            'config.site.title', 'site.metadata.title', 'initState.company.name',
            'appData.company.name', 'pageData.businessInfo.name',
            'initialState.organization.name', 'root.business.name'
        ]

        def clean_name(name):
            """Clean and normalize the extracted name"""
            if not name or not isinstance(name, str):
                return None

            original_name = name
            # Remove everything after common separators
            for sep in ['|', '-', '–', '—', '•', '·', '>', '::', ':']:
                name = name.split(sep)[0].strip()

            # Remove common suffixes/prefixes
            for suffix in ['Inc', 'LLC', 'Ltd', 'Corp', '©', '®', '...']:
                name = re.sub(rf'\b{suffix}\b\.?\s*', '', name, flags=re.IGNORECASE)

            # Remove technical/social prefixes
            for prefix in ['http://', 'https://', 'www.', 'facebook.com/', 'twitter.com/']:
                if name.lower().startswith(prefix):
                    name = name[len(prefix):].strip()

            # Remove excessive whitespace
            name = ' '.join(name.split())

            return name if 2 <= len(name) <= 100 else None

        def score_name(name, source_type, source_key=None):
            """Score a potential business name based on various factors"""
            if not name:
                return 0

            score = 0

            # Score based on source type (higher is better)
            source_scores = {
                'priority_key': 100,
                'direct_key': 80,
                'nested_pattern': 70,
                'string_search': 50
            }
            score += source_scores.get(source_type, 0)

            # Score based on specific key matches
            key_scores = {
                'legalName': 30,
                'businessName': 25,
                'companyName': 25,
                'organizationName': 25,
                'name': 20,
                'title': 15
            }
            if source_key:
                score += key_scores.get(source_key, 0)

            # Score based on name characteristics
            if ' ' in name:  # Multi-word names are more likely
                score += 10
            if any(char.isupper() for char in name[1:]):  # Has internal capitalization
                score += 5
            if len(name) >= 4 and len(name) <= 40:  # Ideal length range
                score += 15
            elif len(name) > 40:  # Too long
                score -= 10

            # Penalize names that look like URLs or have special chars
            if any(sep in name for sep in ['/', '\\', ':', '#', '?']):
                score -= 20

            return score

        # Collect all possible candidates with their scores
        candidates = []

        # 1. Check priority keys first
        priority_keys = ['legalName', 'businessName', 'companyName', 'organizationName']
        for key in priority_keys:
            try:
                value = json_data.get(key)
                if value and isinstance(value, str):
                    cleaned = clean_name(value)
                    if cleaned:
                        score = score_name(cleaned, 'priority_key', key)
                        candidates.append((cleaned, score, f'priority_key:{key}'))
            except (AttributeError, TypeError):
                continue

        # 2. Check all other direct keys
        for key in name_keys:
            if key in priority_keys:  # Skip already checked priority keys
                continue
            try:
                value = json_data.get(key)
                if value and isinstance(value, str):
                    cleaned = clean_name(value)
                    if cleaned:
                        score = score_name(cleaned, 'direct_key', key)
                        candidates.append((cleaned, score, f'direct_key:{key}'))
            except (AttributeError, TypeError):
                continue

        # 3. Check nested patterns
        for pattern in nested_patterns:
            keys = pattern.split('.')
            value = json_data
            try:
                for key in keys:
                    if isinstance(value, list) and key.isdigit() and int(key) < len(value):
                        value = value[int(key)]
                    else:
                        value = value[key]
                if isinstance(value, str):
                    cleaned = clean_name(value)
                    if cleaned:
                        score = score_name(cleaned, 'nested_pattern', pattern)
                        candidates.append((cleaned, score, f'nested_pattern:{pattern}'))
            except (KeyError, TypeError, AttributeError, IndexError, ValueError):
                continue

        # 4. Search through all string values as fallback
        def search_strings(data, max_length=50):
            """Recursively search for potential name strings in JSON"""
            if isinstance(data, dict):
                for k, v in data.items():
                    # Skip technical keys
                    if any(skip in k.lower() for skip in ['id', 'url', 'path', 'slug', 'image']):
                        continue
                    result = search_strings(v, max_length)
                    if result:
                        return result
            elif isinstance(data, list):
                for item in data:
                    result = search_strings(item, max_length)
                    if result:
                        return result
            elif isinstance(data, str) and 2 <= len(data) <= max_length:
                # Basic heuristics for business names
                if (any(char.isupper() for char in data) and
                        ' ' in data and
                        not data.startswith(('http', 'www')) and
                        not any(word in data.lower() for word in ['home', 'page', 'welcome'])):
                    cleaned = clean_name(data)
                    if cleaned:
                        return cleaned
            return None

        fallback_candidate = search_strings(json_data)
        if fallback_candidate:
            cleaned = clean_name(fallback_candidate)
            if cleaned:
                score = score_name(cleaned, 'string_search')
                candidates.append((cleaned, score, 'string_search'))

        # If we have candidates, return the highest scoring one
        if candidates:
            # Sort by score descending, then by source priority
            candidates.sort(key=lambda x: (-x[1], x[2]))

            # Get the best candidate
            best_candidate = candidates[0][0]

            # Optional: Compare with domain if available
            if hasattr(self, 'response') and self.response:
                domain = self.response.url.split('/')[2]
                base_domain = '.'.join(domain.split('.')[-2:])
                similarity = self.calculate_domain_similarity(best_candidate, base_domain)
                if similarity > 40:  # Only return if somewhat similar to domain
                    return best_candidate
                else:
                    # If domain similarity is low, consider second best candidate
                    if len(candidates) > 1:
                        second_candidate = candidates[1][0]
                        similarity = self.calculate_domain_similarity(second_candidate, base_domain)
                        if similarity > 40:
                            return second_candidate
                    return self._get_fallback_name(base_domain)
            return best_candidate

        return None

    def _find_keys_in_json(self, json_obj, target_keys):
        """Recursively search for target keys in a JSON object"""
        if isinstance(json_obj, dict):
            for key, value in json_obj.items():
                if key.lower() in target_keys and value:
                    return value
                if isinstance(value, (dict, list)):
                    result = self._find_keys_in_json(value, target_keys)
                    if result:
                        return result
        elif isinstance(json_obj, list):
            for item in json_obj:
                if isinstance(item, (dict, list)):
                    result = self._find_keys_in_json(item, target_keys)
                    if result:
                        return result
        return None

    def _extract_text_from_json(self, json_obj):
        """Extract all string values from a JSON object for text searching"""
        text_values = []

        def extract_strings(obj):
            if isinstance(obj, str):
                text_values.append(obj)
            elif isinstance(obj, dict):
                for value in obj.values():
                    extract_strings(value)
            elif isinstance(obj, list):
                for item in obj:
                    extract_strings(item)

        extract_strings(json_obj)
        return ' '.join(text_values)

    def _process_json_response(self, response, json_data):
        """Process JSON responses similarly to HTML but with JSON-specific extraction"""
        contact_info = {
            'emails': set(),
            'phones': set(),
            'addresses': set()
        }

        # Extract from JSON structure
        text_content = self._extract_text_from_json(json_data)

        # Extract emails
        for email in self.email_pattern.findall(text_content):
            contact_info['emails'].add(email.lower())

        # Extract phones
        for phone in self.phone_pattern.findall(text_content):
            if isinstance(phone, tuple):
                phone = ''.join(phone)
            normalized = self._normalize_phone(phone)
            if normalized:
                contact_info['phones'].add(normalized)

        # Extract addresses
        for address in self.address_pattern.findall(text_content):
            if self._is_likely_address(address):
                contact_info['addresses'].add(address)

        business_name = self._extract_business_name_from_json(json_data)
        if not business_name:
            domain = urlparse(response.url).netloc
            business_name = domain.replace('www.', '')

        if contact_info['emails'] or contact_info['phones'] or contact_info['addresses']:
            cleaned_info = self.clean_contact_info(contact_info)

            item = {
                'business_name': business_name,
                'emails': list(cleaned_info['emails']),
                'phones': list(cleaned_info['phones']),
                'addresses': list(cleaned_info['addresses']),
                'source_url': response.url,
                'found_on_pages': [response.url],
                'categories': [],
                'description': '',
                'year_established': '',
                'business_hours': {},
                'social_media': {},
                'extraction_method': 'json',
                'confidence_score': 80,
                'verified': False,
                'discovery_date': datetime.now().isoformat()
            }

            yield item

    def extract_structured_contact_info(self, response):
        """Extract contact information from structured data on the page"""
        contact_data = {
            'emails': set(),
            'phones': set(),
            'addresses': set(),
            'websites': set(),
            'social_links': set(),
            'contact_links': set(),
            'organizations': set(),
            'geo_locations': set()
        }

        # Extract from schema.org markup
        if response.selector.type == 'html':
            # Look for Organization schema structured data
            schema_json = response.css('script[type="application/ld+json"]::text').getall()
            for json_text in schema_json:
                try:
                    data = json.loads(json_text)
                    contact_data = self._process_schema_data(data, contact_data)
                except json.JSONDecodeError:
                    continue

            # Extract from contact page-specific elements
            contact_data = self._extract_from_contact_elements(response, contact_data)

            # Extract from vCard if present
            contact_data = self._extract_from_vcard(response, contact_data)

        return contact_data

    def _process_schema_data(self, data, contact_data):
        """Process schema.org JSON-LD data to extract contact information with robust validation"""
        # Handle arrays by processing each item
        if isinstance(data, list):
            for item in data:
                self._process_schema_data(item, contact_data)
            return contact_data

        # Skip if not a dictionary
        if not isinstance(data, dict):
            return contact_data

        # Define field processors
        def process_email(email):
            if isinstance(email, str):
                email = email.strip()
                if '@' in email and self.email_pattern.match(email):
                    contact_data['emails'].add(email.lower())  # Normalize to lowercase
            elif isinstance(email, list):
                for e in email:
                    process_email(e)

        def process_phone(phone):
            if isinstance(phone, str):
                phone = self._normalize_phone(phone.strip())  # Assume you have a normalization method
                if self.phone_pattern.match(phone):
                    contact_data['phones'].add(phone)
            elif isinstance(phone, list):
                for p in phone:
                    process_phone(p)

        def process_address(address):
            if isinstance(address, str):
                contact_data['addresses'].add(address.strip())
            elif isinstance(address, dict):
                address_parts = []
                fields = [
                    ('streetAddress', 'streetAddress'),
                    ('addressLocality', 'city'),
                    ('addressRegion', 'state'),
                    ('postalCode', 'postalCode'),
                    ('addressCountry', 'country')
                ]

                for field, label in fields:
                    if field in address and address[field]:
                        address_parts.append(f"{label}: {address[field]}")

                if address_parts:
                    contact_data['addresses'].add('\n'.join(address_parts))
            elif isinstance(address, list):
                for addr in address:
                    process_address(addr)

        def process_website(url):
            if isinstance(url, str):
                url = url.strip()
                if url and (url.startswith('http://') or url.startswith('https://')):
                    contact_data['websites'].add(url.rstrip('/'))
            elif isinstance(url, list):
                for u in url:
                    process_website(u)

        def process_social(social):
            social_platforms = {
                'facebook.com': 'Facebook',
                'twitter.com': 'Twitter',
                'linkedin.com': 'LinkedIn',
                'instagram.com': 'Instagram'
            }

            if isinstance(social, str):
                social = social.strip().lower()
                for domain, platform in social_platforms.items():
                    if domain in social:
                        contact_data['social_links'].add(f"{platform}: {social}")
                        break
            elif isinstance(social, dict):
                if 'sameAs' in social:
                    process_social(social['sameAs'])
                if 'url' in social:
                    process_social(social['url'])

        # Process known contact fields
        if 'email' in data:
            process_email(data['email'])

        if 'telephone' in data:
            process_phone(data['telephone'])

        if 'address' in data:
            process_address(data['address'])

        if 'url' in data or 'sameAs' in data:
            website = data.get('url', data.get('sameAs'))
            process_website(website)

        if 'contactPoint' in data:
            if isinstance(data['contactPoint'], list):
                for cp in data['contactPoint']:
                    self._process_schema_data(cp, contact_data)
            elif isinstance(data['contactPoint'], dict):
                self._process_schema_data(data['contactPoint'], contact_data)

        # Process potential nested contact info
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                self._process_schema_data(value, contact_data)

        return contact_data

    def _normalize_phone(self, phone):
        """Normalize Australian phone numbers to consistent format"""
        if not phone:
            return None

        # Remove all non-digit characters except leading +
        digits = re.sub(r'(?!^\+)[^\d]', '', str(phone))

        # Handle international format
        if digits.startswith('61'):
            digits = '+' + digits
        elif digits.startswith('0061'):
            digits = '+61' + digits[4:]

        # Remove leading 0 if present after country code
        if digits.startswith('+610'):
            digits = '+61' + digits[4:]

        # Format QLD numbers (07 area code)
        if digits.startswith('07') and len(digits) == 10:
            return f"({digits[:2]}) {digits[2:6]} {digits[6:]}"

        # Format mobile numbers
        if digits.startswith('04') and len(digits) == 10:
            return f"{digits[:2]} {digits[2:5]} {digits[5:]}"

        # Fallback formatting
        if digits.startswith('+61'):
            return f"{digits[:3]} {digits[3:5]} {digits[5:8]} {digits[8:]}"

        return digits

    def _extract_from_contact_elements(self, response, contact_data):
        """Extract contact info from common contact page HTML elements with improved accuracy"""
        # Initialize contact data structure
        if not contact_data:
            contact_data = {
                'emails': set(),
                'phones': set(),
                'addresses': set(),
                'websites': set(),
                'social_links': set(),
                'contact_links': set(),
                'organizations': set(),
                'geo_locations': set()
            }

        # Clean and process all extracted data
        def _clean_text(text):
            """Clean and normalize extracted text"""
            if not text:
                return None
            text = ' '.join(text.strip().split())  # Normalize whitespace
            # Remove common prefixes in one pass
            prefixes = ['mailto:', 'tel:', 'callto:', 'sms:']
            for prefix in prefixes:
                if text.lower().startswith(prefix):
                    text = text[len(prefix):]
            return text if text else None

        def _decode_cloudflare_email(encoded_email):
            """Decode Cloudflare-obfuscated email"""
            try:
                decoded = ""
                k = int(encoded_email[:2], 16)
                for i in range(2, len(encoded_email), 2):
                    if i + 2 <= len(encoded_email):
                        hex_char = encoded_email[i:i + 2]
                        decoded += chr(int(hex_char, 16) ^ k)
                return decoded
            except Exception as e:
                self.logger.error(f"Failed to decode Cloudflare email: {e}")
                return None

        def _process_mailto_link(link):
            """Extract email from mailto link"""
            if link.startswith('mailto:'):
                email = link[7:].split('?')[0].split('&')[0]  # Remove parameters
                if self.email_pattern.match(email):
                    return email.lower()
            return None

        def _process_tel_link(link):
            """Extract phone number from tel link"""
            if link.startswith('tel:'):
                phone = link[4:]  # Remove 'tel:' prefix
                return self._normalize_phone(phone)
            return None

        def _extract_phones_from_text(text):
            """Extract phone numbers from text that might contain labels"""
            prefixes = ['phone', 'tel', 'telephone', 'call']
            for prefix in prefixes:
                if prefix.lower() + ':' in text.lower():
                    parts = text.split(':', 1)
                    if len(parts) > 1:
                        return self.phone_pattern.findall(parts[1].strip())
            return self.phone_pattern.findall(text)

        def _looks_like_phone_number(text):
            """Heuristic check if text looks like a phone number"""
            text = text.strip()
            digit_count = sum(c.isdigit() for c in text)
            return 6 <= digit_count <= 15  # Reasonable phone number length

        def _clean_url(url):
            """Normalize and clean URL"""
            if not url:
                return None
            url = url.split('#')[0].split('?')[0].strip()
            return url if url.startswith(('http', 'mailto:', 'tel:')) else None

        # Email extraction
        email_selectors = [
            # Direct Email Links
            'a[href*="mailto:"]::attr(href)',
            'a[href^="mailto:"]::attr(href)',
            'a[href*="email-protection"]::attr(href)',
            'a[href*="email?"]::attr(href)',
            'a[href^="mailto:"]::text',

            # Structured Data
            '*[itemprop="email"]::text',
            '*[itemprop="contactPoint"] [itemprop="email"]::text',
            '[itemtype="https://schema.org/ContactPoint"] [itemprop="email"]::text',
            '.vcard [class="email"]::text',
            '[typeof="Person"] [property="email"]::text',

            # CSS Classes/IDs
            '[class*="email"]::text',
            '[id*="email"]::text',
            '[class*="mail"]::text',
            '.email-link::text, .email-label::text',
            '.obfuscated-email::text',

            # Data Attributes
            '[data-type="email"]::text',
            '[data-email]::text',
            '[data-contact="email"]::text',
            '[data-field="email"]::text',

            # Link Text
            'a[href*="mailto:"] span::text',
            'a:contains("@")::text',

            # Meta Tags
            'meta[property="og:email"]::attr(content)',
            'meta[name="email"]::attr(content)',
            'meta[itemprop="email"]::attr(content)',
            'meta[name="twitter:creator"]::attr(content)',

            # Hidden Patterns
            '[aria-label*="email"]::text',
            '[title*="email"]::text',
            '[data-original-text*="@"]::text',
            '.hidden-email::text',
            'noscript::text',

            # Footer/Contact Sections
            'footer *::text',
            '.contact-info::text, .contact-details::text',
            '.footer-contact::text',
            'address::text',

            # Forms
            'input[type="email"]::attr(value)',
            '[for="email"] + input::attr(value)',

            # Obfuscation
            '.__cf_email__::attr(data-cfemail)',
            'span[data-email-encoded]::attr(data-email-encoded)',
            'script:contains("mailto:")::text',

            # Elementor and similar cases (case-insensitive)
            '.elementor-icon-list-item:contains("Email")::text',
            '.elementor-icon-list-item:contains("email")::text',
            '.elementor-icon-list-item:contains("E-mail")::text',
            '.elementor-icon-list-item:contains("e-mail")::text',
            '.elementor-icon-list-item:contains("Mail")::text',
            '.elementor-icon-list-item:contains("mail")::text',
            '.elementor-icon-list-item:contains("Contact")::text',
            '.elementor-icon-list-item:contains("contact")::text',
            '.elementor-icon-list-item:contains("Inbox")::text',
            '.elementor-icon-list-item:contains("inbox")::text',

            # Text editor elements (case-insensitive)
            '.elementor-text-editor:contains("Email")::text',
            '.elementor-text-editor:contains("email")::text',
            '.elementor-widget-text-editor:contains("Email")::text',
            '.elementor-widget-text-editor:contains("email")::text',

            # Common class patterns (case-insensitive)
            '.icon-list-item:contains("Email")::text',
            '.icon-list-item:contains("email")::text',
            '.contact-item:contains("Email")::text',
            '.contact-item:contains("email")::text',
            '.info-item:contains("Email")::text',
            '.info-item:contains("email")::text',
            '.email-address:contains("Email")::text',
            '.email-address:contains("email")::text',
            '.mail-to::text',
            '.email::text',
            '.contact-email::text',
            '.e-mail::text',

            # List items (case-insensitive)
            'li:contains("Email")::text',
            'li:contains("email")::text',
            'li:contains("E-mail")::text',
            'li:contains("e-mail")::text',
            'li:contains("Mail")::text',
            'li:contains("mail")::text',
            'li:contains("Contact")::text',
            'li:contains("contact")::text',

            # Span elements (case-insensitive)
            'span:contains("Email")::text',
            'span:contains("email")::text',
            'span.email::text',
            'span.mail::text',
            'span[itemprop="email"]::text',

            # Other common elements (case-insensitive)
            'div:contains("Email")::text',
            'div:contains("email")::text',
            'p:contains("Email")::text',
            'p:contains("email")::text',
            'td:contains("Email")::text',
            'td:contains("email")::text',
            'a[href^="mailto:"]::text',
            'a[href*="email"]::text',
            'a[href*="mail"]::text',

            # Email address patterns (direct matches)
            ':contains("@")::text',  # Basic email pattern
            ':contains(".com")::text',  # Common domain
            ':contains(".net")::text',
            ':contains(".org")::text',

            # Generic text patterns that might contain emails
            '[class*="contact"] *::text',
            '[class*="email"] *::text',
            '[class*="mail"] *::text',
            '[id*="contact"] *::text',
            '[id*="email"] *::text',
            '[id*="mail"] *::text',
            '.footer *::text',
            '.contact-section *::text',
            '.contact-info *::text',
            '.contact-details *::text',
            '[itemprop="email"]::text',
            '[data-type="email"]::text',
        ]

        for selector in email_selectors:
            for item in response.css(selector).getall():
                item = _clean_text(item)
                if not item:
                    continue

                # Handle special cases
                if selector == '.__cf_email__::attr(data-cfemail)':
                    email = _decode_cloudflare_email(item)
                    if email and self.email_pattern.match(email):
                        contact_data['emails'].add(email)
                    continue

                email = _process_mailto_link(item) if 'mailto:' in selector else None
                if email:
                    contact_data['emails'].add(email)
                    continue

                # Standard email extraction
                for found_email in self.email_pattern.findall(item):
                    normalized_email = found_email.lower()
                    if len(normalized_email) <= 254:
                        contact_data['emails'].add(normalized_email)

        # Phone extraction
        phone_selectors = [
            # Content areas likely to contain phone numbers
            'div[class*="content"] p:contains("Phone"), div[class*="content"] p:contains("phone"), '
            'div[class*="content"] p:contains("Tel"), div[class*="content"] p:contains("tel")',
            'div[class*="widget"] p::text, div[class*="widget"] div::text',
            'div.entry-content p::text, div.main-content p::text, div.content p::text',
            'div.section p::text, div.container p::text',
            'footer p::text, footer div::text, footer span::text',

            # Direct telephone links
            'a[href*="tel:"]::attr(href), a[href^="tel:"]::attr(href)',
            'a[href*="telephone:"]::attr(href), a[href*="callto:"]::attr(href)',

            # Structured Data
            '*[itemprop="telephone"]::text, *[itemprop="phone"]::text',
            '.tel::text, .fn::text',

            # CSS Classes/IDs
            '[class*="phone"]::text, [id*="phone"]::text',
            '[class*="contact-"]::text, [id*="contact"]::text',
            '.contact::text, .contact-info::text',
            '.call-us::text, .call-now::text',

            # Data Attributes
            '[data-type="phone"]::text, [data-phone]::text',
            '[data-contact="phone"]::text, [data-number-type="telephone"]::text',

            # Link Text
            'a[href^="tel:"]::text, a[href*="callto:"]::text',

            # Meta Tags
            'meta[property="og:phone_number"]::attr(content)',
            'meta[name="contact"]::attr(content), meta[itemprop="telephone"]::attr(content)',

            # Footer/Address
            'footer::text, address::text',
            '.footer-contact::text, .site-footer__contact::text',

            # Hidden Patterns
            '.hidden-phone::text',
            '[aria-label*="phone"]::text, [title*="phone"]::text',

            # Elementor and similar cases (case-insensitive)
            '.elementor-icon-list-item:contains("Phone")::text',
            '.elementor-icon-list-item:contains("phone")::text',
            '.elementor-icon-list-item:contains("Mobile")::text',
            '.elementor-icon-list-item:contains("mobile")::text',
            '.elementor-icon-list-item:contains("Tel")::text',
            '.elementor-icon-list-item:contains("tel")::text',
            '.elementor-icon-list-item:contains("Call")::text',
            '.elementor-icon-list-item:contains("call")::text',
            '.elementor-icon-list-item:contains("Contact")::text',
            '.elementor-icon-list-item:contains("contact")::text',

            # Text editor elements (case-insensitive)
            '.elementor-text-editor:contains("Phone")::text',
            '.elementor-text-editor:contains("phone")::text',
            '.elementor-widget-text-editor:contains("Phone")::text',
            '.elementor-widget-text-editor:contains("phone")::text',

            # Common class patterns (case-insensitive)
            '.icon-list-item:contains("Phone")::text',
            '.icon-list-item:contains("phone")::text',
            '.contact-item:contains("Phone")::text',
            '.contact-item:contains("phone")::text',
            '.info-item:contains("Phone")::text',
            '.info-item:contains("phone")::text',
            '.phone-number:contains("Phone")::text',
            '.phone-number:contains("phone")::text',
            '.tel-number::text',
            '.phone::text',
            '.mobile::text',
            '.telephone::text',

            # List items (case-insensitive)
            'li:contains("Phone")::text',
            'li:contains("phone")::text',
            'li:contains("Mobile")::text',
            'li:contains("mobile")::text',
            'li:contains("Tel")::text',
            'li:contains("tel")::text',
            'li:contains("Call")::text',
            'li:contains("call")::text',

            # Span elements (case-insensitive)
            'span:contains("Phone")::text',
            'span:contains("phone")::text',
            'span:contains("Mobile")::text',
            'span:contains("mobile")::text',
            'span.phone::text',
            'span.mobile::text',

            # Other common elements (case-insensitive)
            'div:contains("Phone")::text',
            'div:contains("phone")::text',
            'p:contains("Phone")::text',
            'p:contains("phone")::text',
            'td:contains("Phone")::text',
            'td:contains("phone")::text',
            'a[href^="tel:"]::text',
            'a[href*="phone"]::text',

            # Phone number patterns (direct matches)
            ':contains("+1")::text',  # US/Canada
            ':contains("+44")::text',  # UK
            ':contains("+61")::text',  # Australia
            ':contains("+49")::text',  # Germany

            # Generic text patterns that might contain phones
            '[class*="contact"] *::text',
            '[class*="phone"] *::text',
            '[class*="tel"] *::text',
            '[id*="contact"] *::text',
            '[id*="phone"] *::text',
            '[id*="tel"] *::text',
            '.footer *::text',
            '.contact-section *::text',
            '.contact-info *::text',
            '.contact-details *::text'
        ]

        for selector in phone_selectors:
            for item in response.css(selector).getall():
                item = _clean_text(item)
                if not item:
                    continue

                # Handle tel: links
                phone = _process_tel_link(item) if 'tel:' in selector else None
                if phone:
                    contact_data['phones'].add(phone)
                    continue

                # Enhanced text processing
                if any(keyword.lower() in item.lower() for keyword in ['phone', 'tel', 'call']):
                    phones = _extract_phones_from_text(item)
                    for found_phone in phones:
                        if isinstance(found_phone, tuple):
                            found_phone = ''.join(found_phone)
                        normalized = self._normalize_phone(found_phone)
                        if normalized:
                            contact_data['phones'].add(normalized)
                    continue

                # Check for standalone numbers
                if _looks_like_phone_number(item):
                    normalized = self._normalize_phone(item)
                    if normalized:
                        contact_data['phones'].add(normalized)
                    continue

                # Standard phone extraction
                for found_phone in self.phone_pattern.findall(item):
                    if isinstance(found_phone, tuple):
                        found_phone = ''.join(found_phone)
                    normalized = self._normalize_phone(found_phone)
                    if normalized:
                        contact_data['phones'].add(normalized)

        # Address extraction
        address_selectors = [
            # Structured Data
            '*[itemprop="address"] *::text, *[itemprop="streetAddress"]::text',
            '*[itemprop="addressLocality"]::text, *[itemprop="addressRegion"]::text',
            '*[itemprop="postalCode"]::text, *[itemprop="addressCountry"]::text',
            '[itemtype="https://schema.org/PostalAddress"] *::text',
            '.adr::text, .vcard *::text',

            # CSS Classes/IDs
            '[class*="address"]::text, [id*="address"]::text',
            '[class*="location"]::text, .contact-address::text',
            '.office-address::text, .physical-address::text',
            '.map-container::text, .footer-address::text',

            # HTML Elements
            'address::text, address > *::text',

            # Data Attributes
            '[data-type="address"]::text, [data-address]::text',
            '[data-field="street"]::text, [data-location="address"]::text',

            # Meta Tags
            'meta[property="og:street-address"]::attr(content)',
            'meta[property="business:contact_data:street_address"]::attr(content)',
            'meta[name="address"]::attr(content)',

            # Hidden Patterns
            '[aria-label*="address"]::text, [title*="address"]::text',
            '.hidden-address::text',

            # Footer/Contact
            'footer *::text, .footer__contact::text',
            '.site-footer address::text',
            '.contact-info::text, .contact-details::text',

            # Tables/Lists
            'table.contact-table td::text, li.address::text',
            '.address-list li::text',

            # Geographic
            '[href*="maps.google.com"]::text',
            '[src*="maps.googleapis.com"]::attr(alt)',
            '[class*="zipcode"]::text, [class*="postcode"]::text',
        ]

        address_parts = []
        for selector in address_selectors:
            items = response.css(selector).getall()
            for item in items:
                item = _clean_text(item)
                if item:
                    address_parts.append(item)

        # Combine and validate addresses
        if address_parts:
            full_address = ' '.join(address_parts)
            if (self.address_pattern.search(full_address) or
                    (full_address.count(',') >= 1 and len(full_address) > 20)):
                if len(full_address) < 200:
                    contact_data['addresses'].add(full_address)

            for part in address_parts:
                if (self.address_pattern.search(part) or
                        (part.count(',') >= 1 and len(part) > 15)):
                    if len(part) < 200:
                        contact_data['addresses'].add(part)

        # Contact links extraction
        contact_link_selectors = [
            # URL Patterns
            'a[href*="contact"]::attr(href), a[href*="about"]::attr(href)',
            'a[href*="connect"]::attr(href), a[href*="reach"]::attr(href)',
            'a[href*="get-in-touch"]::attr(href), a[href*="talk-to-us"]::attr(href)',
            'a[href*="support"]::attr(href), a[href*="help"]::attr(href)',
            'a[href*="feedback"]::attr(href), a[href*="inquiry"]::attr(href)',
            'a[href*="hello"]::attr(href), a[href*="message"]::attr(href)',
            'a[href*="mailto:"]::attr(href), a[href*="tel:"]::attr(href)',

            # CSS Classes
            '.contact-link::attr(href), .contact-us::attr(href)',
            '.contact-btn::attr(href), .footer-contact::attr(href)',
            '.nav-contact::attr(href), [class*="contact"] a::attr(href)',
            '.help-link::attr(href), .support-link::attr(href)',
            '.connect-link::attr(href), .social-contact::attr(href)',
            '.cta-contact::attr(href), .menu-contact::attr(href)',

            # IDs
            '[id*="contact"] a::attr(href), #contact::attr(href)',
            '#contact-us::attr(href)',

            # Text Content
            'a:contains("Contact")::attr(href), a:contains("Email Us")::attr(href)',
            'a:contains("Call Us")::attr(href), a:contains("Get in Touch")::attr(href)',
            'a:contains("Reach Out")::attr(href), a:contains("Support")::attr(href)',
            'a:contains("Talk to a Human")::attr(href)',

            # Structured Data
            '[itemprop="contactPoint"] a::attr(href)',
            '[itemprop="email"]::attr(href), [data-type="contact"] a::attr(href)',
            '[data-action="contact"]::attr(href)',

            # Footer/Header
            'footer a[href*="contact"]::attr(href)',
            'header a[href*="contact"]::attr(href)',
            '.site-footer a[href*="mailto:"]::attr(href)',

            # Social Media
            '.social-links a[href*="twitter.com"]::attr(href)',
            '.social-links a[href*="linkedin.com"]::attr(href)',
            '.social-links a[href*="facebook.com"]::attr(href)',
        ]

        seen_urls = set()
        for selector in contact_link_selectors:
            for url in response.css(selector).getall():
                url = _clean_url(url)
                if not url:
                    continue

                if url not in seen_urls:
                    seen_urls.add(url)
                    if url.startswith('http'):
                        contact_data['contact_links'].add(url)
                    elif url.startswith('mailto:'):
                        email = _process_mailto_link(url)
                        if email:
                            contact_data['emails'].add(email)
                    elif url.startswith('tel:'):
                        phone = _process_tel_link(url)
                        if phone:
                            contact_data['phones'].add(phone)

        return contact_data

    def extract_from_text_elements(self, text_content):
        contact_info = {
            'emails': set(),
            'phones': set()
        }
        try:
            """Enhanced extraction from text elements containing labels like 'Email:', 'Phone:' etc."""
            # Email patterns that handle labeled cases
            labeled_email_patterns = [
                r'(?:email|e-mail|mail)\s*[:=]\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
                r'(?:email|e-mail|mail)\s*[:=]\s*([^<\s]+@[^>\s]+)'
            ]

            for pattern in labeled_email_patterns:
                for match in re.finditer(pattern, text_content, re.IGNORECASE):
                    email = match.group(1).strip()
                    if self.email_pattern.match(email):
                        contact_info['emails'].add(email.lower())

            # Phone patterns that handle labeled cases
            labeled_phone_patterns = [
                r'(?:phone|mobile|tel|telephone|call)\s*[:=]\s*([+\d][\d\s\-()]{7,})',
                r'(?:phone|mobile|tel|telephone|call)\s*[:=]\s*([\d\s\-()]{8,})'
            ]

            for pattern in labeled_phone_patterns:
                for match in re.finditer(pattern, text_content, re.IGNORECASE):
                    phone = match.group(1).strip()
                    # Clean and normalize the phone number
                    phone = re.sub(r'[^\d+]', '', phone)
                    if self.phone_pattern.match(phone):
                        contact_info['phones'].add(self._normalize_phone(phone))

            return contact_info
        except Exception as e:
            self.logger.warning(f"Failed extracting from text elements: {e}")
            return contact_info

    def _extract_from_vcard(self, response, contact_data):
        """Extract contact info from vCard/microformats with comprehensive field support"""
        if not contact_data:
            contact_data = {
                'emails': set(),
                'phones': set(),
                'addresses': set(),
                'websites': set(),
                'social_links': set(),
                'contact_links': set(),
                'organizations': set(),
                'geo_locations': set()
            }

        # Expanded vCard/microformat selectors
        vcard_selectors = [
            '.vcard', '[itemtype*="vcard"]', '.h-card',
            '[typeof="vcard:VCard"]', '*[itemscope][itemtype*="vcard"]'
        ]

        def clean_text(text):
            """Normalize whitespace and clean text"""
            if not text:
                return None
            return ' '.join(text.strip().split())

        for vcard_selector in vcard_selectors:
            for vcard in response.css(vcard_selector):
                # Extract emails with multiple format support
                email_selectors = [
                    '.email::text', '.u-email::text',
                    '[itemprop="email"]::text', 'a[href^="mailto:"]::text',
                    'a[href^="mailto:"]::attr(href)', '.email a::text'
                ]
                for selector in email_selectors:
                    for email in vcard.css(selector).getall():
                        email = clean_text(email)
                        if email and email.startswith('mailto:'):
                            email = email[7:]
                        if email and '@' in email and self.email_pattern.match(email):
                            contact_data['emails'].add(email.lower())

                # Extract phones with type differentiation
                phone_selectors = [
                    '.tel', '.p-tel', '[itemprop="telephone"]',
                    '.phone', '.telephone', 'a[href^="tel:"]'
                ]
                for selector in phone_selectors:
                    for phone in vcard.css(f'{selector}::text, {selector}::attr(href)').getall():
                        phone = clean_text(phone)
                        if phone and phone.startswith('tel:'):
                            phone = phone[4:]
                        if phone and self.phone_pattern.match(phone):
                            normalized = self._normalize_phone(phone)
                            if normalized:
                                # Try to extract phone type (mobile, work, etc.)
                                phone_type = vcard.css(f'{selector} .type::text').get()
                                if phone_type:
                                    normalized = f"{normalized} ({phone_type.strip()})"
                                contact_data['phones'].add(normalized)

                # Extract structured addresses
                address_selectors = [
                    '.adr', '.p-adr', '[itemprop="address"]',
                    '.address', '.street-address'
                ]
                for selector in address_selectors:
                    addr = vcard.css(selector)
                    if addr:
                        # Extract address components
                        components = {
                            'street': addr.css('.street-address::text, .p-street-address::text').get(),
                            'locality': addr.css('.locality::text, .p-locality::text').get(),
                            'region': addr.css('.region::text, .p-region::text').get(),
                            'postcode': addr.css('.postal-code::text, .p-postal-code::text').get(),
                            'country': addr.css('.country-name::text, .p-country-name::text').get()
                        }
                        # Build formatted address
                        parts = [clean_text(v) for k, v in components.items() if clean_text(v)]
                        if parts:
                            contact_data['addresses'].add(', '.join(parts))

                        # Extract full address text as fallback
                        full_text = addr.css('::text').getall()
                        if full_text:
                            full_address = ' '.join(clean_text(t) for t in full_text if clean_text(t))
                            if len(full_address) > 15:  # Basic length check
                                contact_data['addresses'].add(full_address)

                # Extract additional fields
                org = vcard.css('.org::text, .p-org::text, [itemprop="organization"]::text').get()
                if org:
                    contact_data['organizations'].add(clean_text(org))

                website = vcard.css('.url::attr(href), .u-url::attr(href), [itemprop="url"]::attr(href)').get()
                if website and website.startswith('http'):
                    contact_data['websites'].add(website.split('?')[0].split('#')[0])

                # Extract geo coordinates if available
                geo = vcard.css('.geo, .p-geo, [itemprop="geo"]')
                if geo:
                    lat = geo.css('.latitude::text, .p-latitude::text').get()
                    lon = geo.css('.longitude::text, .p-longitude::text').get()
                    if lat and lon:
                        contact_data['geo_locations'].add(f"{lat},{lon}")

        return contact_data

    def extract_social_media(self, response):
        """Extract and normalize social media profiles from the page with comprehensive coverage"""
        social_media = {}

        if response.selector.type != 'html':
            return social_media

        # Expanded social media patterns with better matching
        social_patterns = {
            'facebook': {
                'domains': ['facebook.com', 'fb.com', 'fb.me'],
                'patterns': [r'facebook\.com\/[^\/?\s]+', r'fb\.com\/[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'twitter': {
                'domains': ['twitter.com', 'x.com', 't.co'],
                'patterns': [r'twitter\.com\/[^\/?\s]+', r'x\.com\/[^\/?\s]+'],
                'clean': lambda x: x.split('/status/')[0].rstrip('/')
            },
            'linkedin': {
                'domains': ['linkedin.com', 'linked.in'],
                'patterns': [
                    r'linkedin\.com\/company\/[^\/?\s]+',
                    r'linkedin\.com\/in\/[^\/?\s]+',
                    r'linkedin\.com\/school\/[^\/?\s]+'
                ],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'instagram': {
                'domains': ['instagram.com', 'instagr.am'],
                'patterns': [r'instagram\.com\/[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'youtube': {
                'domains': ['youtube.com', 'youtu.be'],
                'patterns': [
                    r'youtube\.com\/c\/[^\/?\s]+',
                    r'youtube\.com\/channel\/[^\/?\s]+',
                    r'youtube\.com\/user\/[^\/?\s]+',
                    r'youtu\.be\/[^\/?\s]+'
                ],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'pinterest': {
                'domains': ['pinterest.com'],
                'patterns': [r'pinterest\.com\/[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'tiktok': {
                'domains': ['tiktok.com'],
                'patterns': [r'tiktok\.com\/@[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'reddit': {
                'domains': ['reddit.com'],
                'patterns': [r'reddit\.com\/r\/[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            },
            'whatsapp': {
                'domains': ['wa.me', 'whatsapp.com'],
                'patterns': [r'wa\.me\/[^\/?\s]+'],
                'clean': lambda x: x.split('?')[0].rstrip('/')
            }
        }

        def normalize_url(url):
            """Normalize URL by removing common tracking parameters"""
            url = url.strip().lower()
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
            return url.split('#')[0].split('?')[0].rstrip('/')

        # Check both href attributes and text content
        for link in response.css('a[href*="."]::attr(href)').getall():
            link = normalize_url(link)

            for platform, data in social_patterns.items():
                # Skip if we already found this platform
                if platform in social_media:
                    continue

                # Check domain match first
                if any(domain in link for domain in data['domains']):
                    # Then verify with more precise pattern matching
                    for pattern in data['patterns']:
                        if re.search(pattern, link):
                            cleaned = data['clean'](link)
                            social_media[platform] = cleaned
                            break

        # Additional check for OpenGraph social media tags
        og_platforms = {
            'facebook': 'og:facebook',
            'twitter': 'og:twitter',
            'instagram': 'og:instagram'
        }

        for platform, prop in og_platforms.items():
            if platform not in social_media:
                og_url = response.css(f'meta[property="{prop}"]::attr(content)').get()
                if og_url:
                    social_media[platform] = normalize_url(og_url)

        return social_media

    def extract_business_hours(self, response):
        """Extract structured business hours from HTML response using multiple methods"""
        if response.selector.type != 'html':
            return {}

        hours = {}
        days_of_week = ['monday', 'tuesday', 'wednesday', 'thursday',
                        'friday', 'saturday', 'sunday']

        # 1. First try schema.org/openingHours (most structured)
        schema_json = response.css('script[type="application/ld+json"]::text').getall()
        for json_text in schema_json:
            try:
                data = json.loads(json_text, strict=False)  # strict=False handles some malformed JSON
                if isinstance(data, list):
                    for item in data:
                        hours_data = self._extract_hours_from_schema(item)
                        if hours_data:
                            return hours_data
                else:
                    hours_data = self._extract_hours_from_schema(data)
                    if hours_data:
                        return hours_data
            except (json.JSONDecodeError, AttributeError, KeyError) as e:
                continue

        # 2. Try common business hours selectors with improved parsing
        hours_selectors = [
            '.business-hours', '.hours', '.opening-hours',
            '[itemprop="openingHours"]', '.schedule', '#business-hours',
            '.working-hours', '.store-hours', '.time-table',
            '.office-hours', '.service-hours', '.hours-table'
        ]

        for selector in hours_selectors:
            hours_element = response.css(selector)
            if not hours_element:
                continue

            # Try different parsing strategies in order of preference

            # Strategy 1: Day-specific elements (most structured)
            day_found = False
            for day in days_of_week:
                day_selectors = [
                    f'.{day}', f'.{day}-hours', f'.{day}-time',
                    f'[data-day="{day}"]', f'[data-day*="{day[:3]}"]',
                    f'tr[data-day="{day}"] td:last-child',
                    f'.day-{day}', f'li[data-day="{day}"]'
                ]
                for day_selector in day_selectors:
                    day_elem = hours_element.css(f'{day_selector}::text, {day_selector} *::text').get()
                    if day_elem:
                        hours[day] = self._clean_hours_text(day_elem)
                        day_found = True

            if day_found:
                return hours

            # Strategy 2: Table structure
            rows = hours_element.css('tr')
            if len(rows) >= 5:  # Likely a days table
                for row in rows:
                    day_cell = row.css('td:first-child::text, th:first-child::text').get()
                    time_cell = row.css('td:last-child::text, th:last-child::text').get()
                    if day_cell and time_cell:
                        day = self._match_day_name(day_cell.lower())
                        if day:
                            hours[day] = self._clean_hours_text(time_cell)

                if hours:
                    return hours

            # Strategy 3: List items
            list_items = hours_element.css('li::text, li div::text, li span::text').getall()
            if list_items and len(list_items) >= 5:
                for item in list_items:
                    item = item.strip()
                    if not item:
                        continue
                    # Try to split "Monday: 9am-5pm" format
                    if ':' in item:
                        day_part, time_part = item.split(':', 1)
                        day = self._match_day_name(day_part.lower())
                        if day:
                            hours[day] = self._clean_hours_text(time_part)
                    # Try to match day names directly
                    else:
                        day = self._match_day_name(item.lower())
                        if day:
                            continue  # Next item should be hours

                if hours:
                    return hours

            # Strategy 4: Raw text parsing (last resort)
            all_text = ' '.join([t.strip() for t in hours_element.css('::text').getall() if t.strip()])
            if all_text:
                hours['raw'] = self._clean_hours_text(all_text)
                return hours

        # 3. Fallback to meta tags (some sites put hours in meta)
        meta_hours = response.css('meta[property="business:hours"], meta[name="business:hours"]::attr(content)').get()
        if meta_hours:
            hours['raw'] = self._clean_hours_text(meta_hours)
            return hours

        return hours

    def _match_day_name(self, text):
        """Helper to match day names from partial text"""
        days_map = {
            'mon': 'monday', 'tue': 'tuesday', 'wed': 'wednesday',
            'thu': 'thursday', 'fri': 'friday', 'sat': 'saturday',
            'sun': 'sunday'
        }

        for abbrev, full_day in days_map.items():
            if abbrev in text or full_day in text:
                return full_day
        return None

    def _clean_hours_text(self, text):
        """Clean and standardize hours text"""
        if not text:
            return text

        # Common replacements
        replacements = {
            ' - ': '-',
            ' to ': '-',
            'noon': '12:00pm',
            'midnight': '12:00am',
            'closed': 'Closed',
            '24/7': 'Open 24 hours',
            '&ndash;': '-',
            '–': '-',
            '—': '-'
        }

        text = text.strip()
        for k, v in replacements.items():
            text = text.replace(k, v)

        # Standardize time formats
        text = re.sub(r'(\d)([ap]m)', r'\1 \2', text, flags=re.IGNORECASE)
        text = re.sub(r'(\d+)(:)?(\d*)\s*([ap]m)', r'\1\3 \4', text, flags=re.IGNORECASE)

        return text

    def _extract_hours_from_schema(self, data):
        """Extract and normalize business hours from schema.org data.

        Args:
            data: JSON-LD or dictionary containing schema.org markup

        Returns:
            dict: Normalized hours in format {
                'monday': {'opens': '09:00', 'closes': '17:00'},
                'tuesday': {'opens': '09:00', 'closes': '17:00'},
                ...
            }
            or empty dict if no hours found
        """

        def normalize_day(day_str):
            """Normalize day names to lowercase weekday names"""
            if not day_str:
                return None
            day = day_str.lower().replace('http://schema.org/', '').replace('https://schema.org/', '')
            # Handle both full names and abbreviations
            day_map = {
                'mo': 'monday', 'mon': 'monday', 'monday': 'monday',
                'tu': 'tuesday', 'tue': 'tuesday', 'tuesday': 'tuesday',
                'we': 'wednesday', 'wed': 'wednesday', 'wednesday': 'wednesday',
                'th': 'thursday', 'thu': 'thursday', 'thursday': 'thursday',
                'fr': 'friday', 'fri': 'friday', 'friday': 'friday',
                'sa': 'saturday', 'sat': 'saturday', 'saturday': 'saturday',
                'su': 'sunday', 'sun': 'sunday', 'sunday': 'sunday'
            }
            return day_map.get(day.split('/')[-1].lower())

        def normalize_time(time_str):
            """Normalize time strings to HH:MM format"""
            if not time_str:
                return None
            # Handle various time formats (e.g., "09:00:00", "9AM", "17:00")
            try:
                from datetime import datetime
                dt = datetime.strptime(time_str.split('T')[-1].upper(), '%H:%M:%S')
                return dt.strftime('%H:%M')
            except ValueError:
                try:
                    dt = datetime.strptime(time_str.upper(), '%I:%M%p')
                    return dt.strftime('%H:%M')
                except ValueError:
                    try:
                        dt = datetime.strptime(time_str, '%H:%M')
                        return dt.strftime('%H:%M')
                    except ValueError:
                        return time_str[:5]  # Best effort for other formats

        def parse_opening_hours_spec(spec):
            """Parse an openingHoursSpecification object"""
            if not isinstance(spec, dict):
                return None

            day_of_week = spec.get('dayOfWeek')
            opens = normalize_time(spec.get('opens'))
            closes = normalize_time(spec.get('closes'))

            if not day_of_week or not (opens or closes):
                return None

            days = []
            if isinstance(day_of_week, list):
                days.extend(day_of_week)
            else:
                days.append(day_of_week)

            result = {}
            for day in days:
                normalized_day = normalize_day(day)
                if normalized_day:
                    result[normalized_day] = {
                        'opens': opens,
                        'closes': closes,
                        'all_day': opens is None and closes is None  # For 24/7 cases
                    }
            return result if result else None

        # Main processing starts here
        if not data:
            return {}

        if isinstance(data, list):
            for item in data:
                result = self._extract_hours_from_schema(item)
                if result:
                    return result
            return {}

        if not isinstance(data, dict):
            return {}

        hours = {}

        # 1. Check for openingHoursSpecification (preferred method)
        if 'openingHoursSpecification' in data:
            specs = data['openingHoursSpecification']
            if not isinstance(specs, list):
                specs = [specs] if specs else []

            for spec in specs:
                parsed = parse_opening_hours_spec(spec)
                if parsed:
                    hours.update(parsed)

        # 2. Check for openingHours (alternative method)
        elif 'openingHours' in data:
            opening_hours = data['openingHours']
            if isinstance(opening_hours, str):
                hours['hours'] = opening_hours
            elif isinstance(opening_hours, list):
                for i, hour_str in enumerate(opening_hours):
                    if hour_str and isinstance(hour_str, str):
                        hours[f'day_{i}'] = hour_str

        # 3. Recursively check nested objects if no hours found yet
        if not hours:
            for value in data.values():
                if isinstance(value, (dict, list)):
                    result = self._extract_hours_from_schema(value)
                    if result:
                        return result

        return hours

    def extract_business_details(self, response):
        """Extract business details including categories, description, and year established."""
        if response.selector.type != 'html':
            return {
                'categories': [],
                'description': '',
                'year_established': '',
                'website': response.url
            }

        details = {
            'categories': set(),  # Using set to automatically avoid duplicates
            'description': '',
            'year_established': '',
            'website': response.url
        }

        # Extract descriptions from meta tags
        description_sources = [
            ('meta[name="description"]::attr(content)', ''),
            ('meta[property="og:description"]::attr(content)', '')
        ]

        for selector, current_desc in description_sources:
            desc = response.css(selector).get()
            if desc and (not current_desc or len(desc) > len(current_desc)):
                details['description'] = desc.strip()

        # Process schema.org JSON-LD data
        schema_json = response.css('script[type="application/ld+json"]::text').getall()
        for json_text in schema_json:
            try:
                data = json.loads(json_text)
                if not isinstance(data, dict):
                    continue

                # Extract categories
                type_value = data.get('@type', '')
                if isinstance(type_value, str):
                    details['categories'].add(type_value)
                elif isinstance(type_value, list):
                    details['categories'].update(t for t in type_value if isinstance(t, str))

                for key in ['category', 'businessType', 'industryType', 'serviceType']:
                    value = data.get(key)
                    if isinstance(value, str):
                        details['categories'].add(value)
                    elif isinstance(value, list):
                        details['categories'].update(v for v in value if isinstance(v, str))

                # Extract description
                schema_desc = data.get('description', '')
                if (isinstance(schema_desc, str) and schema_desc.strip() and
                        (not details['description'] or len(schema_desc) > len(details['description']))):
                    details['description'] = schema_desc.strip()

                # Extract founding year
                if not details['year_established']:
                    for key in ['foundingDate', 'yearEstablished', 'establishedIn']:
                        value = data.get(key)
                        if value:
                            details['year_established'] = str(value)
                            break

            except json.JSONDecodeError:
                continue

        # Extract categories from HTML elements
        category_selectors = [
            '.category::text',
            '[itemprop="category"]::text',
            '.business-category::text',
            '.tag::text'
        ]

        for selector in category_selectors:
            details['categories'].update(
                c.strip() for c in response.css(selector).getall() if c.strip()
            )

        # Convert categories set to list
        details['categories'] = list(details['categories'])

        return details

    def clean_contact_info(self, contact_info):
        """Clean and normalize contact information with special handling for addresses"""
        cleaned = {
            'emails': set(),
            'phones': set(),
            'addresses': set()
        }

        # Email cleaning (existing)
        for email in contact_info['emails']:
            email: str = email.lower().strip()
            if self.email_pattern.match(email) and not email.endswith((".png", ".jpg", ".jpeg", ".svg")):
                cleaned['emails'].add(email)

        # Phone cleaning (existing)
        for phone in contact_info['phones']:
            if isinstance(phone, tuple):
                phone = ''.join(phone)
            phone = self._normalize_phone(phone)
            if phone:
                cleaned['phones'].add(phone)

        for address in contact_info['addresses']:
            norm_addr = self._normalize_address(address)
            if norm_addr and self._is_likely_address(norm_addr):
                cleaned['addresses'].add(norm_addr)

        return cleaned

    def _normalize_address(self, address):
        """More strict address normalization"""
        if not address:
            return None

        # Remove common non-address prefixes/suffixes
        address = re.sub(r'^[^a-zA-Z0-9]*', '', address)  # Leading non-alphanumeric
        address = re.sub(r'[^a-zA-Z0-9]*$', '', address)  # Trailing non-alphanumeric

        # Remove common phrases that might precede addresses
        phrases_to_remove = [
            r'our (?:location|address) is',
            r'find us at',
            r'located at',
            r'visit us at',
            r'we are at',
            r'come see us at',
            r'you can find us at'
        ]

        for phrase in phrases_to_remove:
            address = re.sub(phrase, '', address, flags=re.IGNORECASE)

        # Convert to lowercase and remove extra whitespace
        address = ' '.join(address.lower().strip().split())

        # Standardize common abbreviations
        replacements = {
            'rd': 'road',
            'st': 'street',
            'ave': 'avenue',
            'dr': 'drive',
            'ln': 'lane',
            'ct': 'court',
            'pl': 'place',
            'tce': 'terrace',
            'qld': 'queensland',
            'nsw': 'new south wales',
            'vic': 'victoria',
            'sa': 'south australia',
            'wa': 'western australia',
            'tas': 'tasmania',
            'nt': 'northern territory',
            'act': 'australian capital territory'
        }

        for abbrev, full in replacements.items():
            address = re.sub(rf'\b{abbrev}\b', full, address)

        # Remove punctuation except commas and numbers
        address = re.sub(r'[^\w\s,\d]', '', address)

        # Standardize unit numbers
        address = re.sub(r'unit\s+(\d+)', r'unit \1', address)
        address = re.sub(r'(\d+)\s*/\s*(\d+)', r'\1/\2', address)

        return address.strip()

    def _is_likely_address(self, text):
        """Check if text is likely a real Australian address with smarter filtering"""
        # Basic checks
        if len(text) > 200 or len(text) < 10:
            return False

        # Australian postcode check (4 digits)
        has_postcode = re.search(r'\b\d{4}\b', text) is not None
        if not has_postcode:
            return False

        # Australian state/territory abbreviations and full names
        australian_states = r'\b(?:ACT|Australian Capital Territory|NSW|New South Wales|NT|Northern Territory|QLD|Queensland|SA|South Australia|TAS|Tasmania|VIC|Victoria|WA|Western Australia)\b'

        # Common Australian address components
        address_indicators = [
            # Street addresses
            r'\b\d{1,5}\s+[\w\s]{3,}\s+(?:st(?:reet)?|ave(?:nue)?|rd|road|blvd|ln|lane|dr(?:ive)?|hwy|highway|ct|circuit|cr(?:escent)?|pl(?:ace)?|pde|parade)\b',
            # Unit/flat numbers (Australian style)
            r'\b(?:unit|flat|apartment|apt|suite|ste|shop|level|lvl|floor|fl|room|rm)\s*[a-z0-9/]+\b',
            # Australian suburb format (Suburb STATE Postcode)
            r'\b[\w\s]+,\s*' + australian_states + r'\s+\d{4}\b',
            # Alternative format without comma (Suburb STATE Postcode)
            r'\b[\w\s]+\s+' + australian_states + r'\s+\d{4}\b',
            # PO Boxes
            r'\b(?:p\.?o\.?\s+box|post office box|locked? bag)\s+\d+\b',
            # State abbreviations and names
            australian_states,
            # Common Australian street types
            r'\b(?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|close|cl|circuit|ct|crescent|cr|place|pl|parade|pde|highway|hwy)\b',
            # Common Australian address phrases
            r'\bc\/-[\w\s]+\b',  # Care of
            r'\b(?:north|south|east|west|n|s|e|w)\b',
        ]

        # Phrases that strongly suggest non-address content (Australian context)
        non_address_phrases = [
            # Price mentions
            r'\b(?:price|fee|cost|rate|deposit|bond)\s*:?\s*\$\d+',
            # Business hours
            r'\b(?:open|close|business|trading)\s+(?:hour|time)s?\s*:?.*\d',
            # Days of week
            r'\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\s*-\s*(?:mon|tues|wednes|thurs|fri|satur|sun)day\b',
            # Business phrases
            r'\b(?:pride\s+itself|family\s+feel|fun\s+atmosphere)\b',
            r'\bcent(?:re|er)\s+(?:of|for)\s+[\w\s]+\b',
            # Services/menu
            r'\b(?:menu|reservation|appointment|booking|schedule|hours|service)s?\b',
            # Contact info
            r'\b(?:call|contact|email|phone|mobile)\s*:?\s*[\d@.]+\b',
            # Australian specific non-address terms
            r'\b(?:australian|australia|abn|acn)\b',
            r'\b(?:special|happy)\s+hour\b',
            r'\b(?:breakfast|lunch|dinner)\s+menu\b'
        ]

        # Check for strong non-address indicators first
        for phrase in non_address_phrases:
            if re.search(phrase, text, re.IGNORECASE):
                return False

        # Check for positive address indicators
        address_score = 0
        for indicator in address_indicators:
            if re.search(indicator, text, re.IGNORECASE):
                address_score += 1

        # If we found multiple strong address indicators, it's likely an address
        if address_score >= 2:
            return True

        # Basic structure checks for Australian addresses
        has_street_number = bool(re.search(r'\b\d{1,5}\s+[\w\s]+\b', text))
        has_road_type = bool(re.search(
            r'\b(?:st(?:reet)?|ave(?:nue)?|rd|road|dr(?:ive)?|ln|lane|ct|circuit|cr(?:escent)?|pl(?:ace)?|pde|parade)\b',
            text, re.IGNORECASE))
        has_suburb_state = bool(re.search(
            r'(?:\b[\w\s]+,\s*' + australian_states + r'\s+\d{4}\b)|(?:\b[\w\s]+\s+' + australian_states + r'\s+\d{4}\b)',
            text, re.IGNORECASE))

        return (has_street_number and has_road_type) or has_suburb_state
