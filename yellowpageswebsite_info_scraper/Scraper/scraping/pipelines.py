import multiprocessing
from datetime import datetime
from scrapy.exceptions import DropItem

lock = multiprocessing.Lock()

COMMON_NON_BUSINESS_WORDS = {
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
}


class DuplicateBusinessPipeline:
    def __init__(self):
        self.businesses_seen = {}  # Tracks all processed businesses
        self.address_cache = set()

    def process_item(self, item, spider):
        # Get the adapter - works whether item is already adapted or not
        adapter = item if isinstance(item, ItemAdapter) else ItemAdapter(item)

        business_url = adapter.get('source_url', '').lower().strip()

        if not business_url:
            raise DropItem("Missing business URL")

        # If we've seen this business before, MERGE instead of dropping
        if business_url in self.businesses_seen:
            existing_item = self.businesses_seen[business_url]
            self._merge_items(existing_item, adapter, spider)
            spider.logger.info(f"Updated business: {business_url}")
            return existing_item  # Return the MERGED item
        else:
            self.businesses_seen[business_url] = adapter
            return item

    def _merge_items(self, existing, new, spider):
        """Merge new data into existing business record"""
        # Ensure both are ItemAdapters
        existing_adapter = existing if isinstance(existing, ItemAdapter) else ItemAdapter(existing)
        new_adapter = new if isinstance(new, ItemAdapter) else ItemAdapter(new)

        # Merge emails (avoid duplicates)
        existing_emails = set(existing_adapter.get('emails', []))
        new_emails = set(new_adapter.get('emails', []))
        existing_adapter['emails'] = list(existing_emails.union(new_emails))

        # Merge phones (avoid duplicates)
        existing_phones = set(existing_adapter.get('phones', []))
        new_phones = set(new_adapter.get('phones', []))
        existing_adapter['phones'] = list(existing_phones.union(new_phones))

        # Merge addresses (with deduplication)
        for addr in new_adapter.get('addresses', []):
            norm_addr = spider._normalize_address(addr)
            if norm_addr and norm_addr not in self.address_cache:
                existing_adapter['addresses'].append(addr)
                self.address_cache.add(norm_addr)

        # Update other fields if new data is better
        if new_adapter.get('description') and (
                not existing_adapter.get('description') or len(new_adapter['description']) > len(
                existing_adapter['description'])):
            existing_adapter['description'] = new_adapter['description']

        if new_adapter.get('confidence_score', 0) > existing_adapter.get('confidence_score', 0):
            existing_adapter['confidence_score'] = new_adapter['confidence_score']

        # Update discovery date to the most recent
        existing_adapter['discovery_date'] = max(
            existing_adapter.get('discovery_date', ''),
            new_adapter.get('discovery_date', '')
        )


import os, csv
import uuid, datetime
from itemadapter import ItemAdapter

class CSVExportPipeline:
    def __init__(self):
        self.file = None
        self.writer = None
        self.fieldnames = [
            'Business Name', 'Emails', 'Phone Numbers', 'Addresses',
            'Website', 'Found On Pages', 'Categories', 'Description',
            'Year Established', 'Business Hours', 'Social Media',
            'Extraction Method', 'Confidence Score', 'Verified',
            'Last Verification Date', 'Discovery Date'
        ]

    def open_spider(self, spider):
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:8]
        filename = f"business_contacts_{timestamp}_{unique_id}.csv"
        os.makedirs("outputs", exist_ok=True)
        self.file = open(os.path.join("outputs", filename), 'w', newline='', encoding='utf-8-sig')
        self.writer = csv.DictWriter(self.file, fieldnames=self.fieldnames)
        self.writer.writeheader()

    def close_spider(self, spider):
        self.file.close()

    def process_item(self, item, spider):
        adapter = item if isinstance(item, ItemAdapter) else ItemAdapter(item)
        data = {
            'Business Name': ' '.join(adapter.get('business_name', '').strip().split()),
            'Emails': '; '.join(adapter.get('emails', [])),
            'Phone Numbers': '; '.join(adapter.get('phones', [])),
            'Addresses': '; '.join(adapter.get('addresses', [])),
            'Website': adapter.get('source_url', ''),
            'Found On Pages': '; '.join(adapter.get('found_on_pages', [])),
            'Categories': '; '.join(adapter.get('categories', [])),
            'Description': adapter.get('description', ''),
            'Year Established': adapter.get('year_established', ''),
            'Business Hours': str(adapter.get('business_hours', '')),
            'Social Media': '; '.join(f"{k}:{v}" for k, v in adapter.get('social_media', {}).items()),
            'Extraction Method': adapter.get('extraction_method', ''),
            'Confidence Score': str(adapter.get('confidence_score', '')),
            'Verified': str(adapter.get('verified', '')),
            'Last Verification Date': adapter.get('last_verification_date', ''),
            'Discovery Date': adapter.get('discovery_date', '')
        }
        self.writer.writerow(data)
        return item