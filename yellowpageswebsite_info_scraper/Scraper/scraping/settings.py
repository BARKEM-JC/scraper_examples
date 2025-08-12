SPIDER_MODULES = ['scraping.spiders']
NEWSPIDER_MODULE = 'scraping.spiders'

ROBOTSTXT_OBEY = True

CONCURRENT_REQUESTS = 16  # How mnay concurrent requests total (Increases amount of domains: domains / requests_per_domain)
CONCURRENT_REQUESTS_PER_DOMAIN = 2 # How many requests per domain parallel
DOWNLOAD_DELAY = 2  # Middle ground between aggressive and conservative
#DOWNLOADER_CLIENT_TLS_METHOD = 'TLS'
ROBOTSTXT_DOWNLOAD_TIMEOUT = 2  # Timeout specifically for robots.txt
ROBOTSTXT_USER_AGENT = None  # Let it use the random user agent

DEPTH_PRIORITY = 1  # Higher depth = higher priority
SCHEDULER_DISK_QUEUE = 'scrapy.squeues.PickleFifoDiskQueue'
SCHEDULER_MEMORY_QUEUE = 'scrapy.squeues.FifoMemoryQueue'

HTTPCACHE_ENABLED = True
HTTPCACHE_EXPIRATION_SECS = 7*24*3600  # 1 week cache
HTTPCACHE_IGNORE_MISSING = False
HTTPCACHE_IGNORE_HTTP_CODES = [
    400, # Client errors
    408,  # Request timeout
    429,  #  rate limiting
    500, 502, 503, 504,  # Server errors
    520, 521, 523, 524, #522,  # Cloudflare-specific errors
]
HTTPCACHE_IGNORE_SCHEMES = set()  # Cache all schemes
HTTPCACHE_IGNORE_RESPONSE_CACHE_CONTROLS = ['no-store']  # Still respect most cache headers
HTTPCACHE_STORAGE = "scrapy.extensions.httpcache.FilesystemCacheStorage"

# Auto-throttling adjustments:
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 2.0  # More conservative start
AUTOTHROTTLE_MAX_DELAY = 30.0  # Reduced from 60
AUTOTHROTTLE_TARGET_CONCURRENCY = 2.0  # More conservative than 7.0
AUTOTHROTTLE_DEBUG = True

RETRY_ENABLED = True
RETRY_TIMES = 3
# Settings for maximum resilience
RETRY_HTTP_CODES = [
    400,  # Bad Request (sometimes temporary)
    408,  # Request Timeout (important to add!)
    429,  # Too Many Requests (essential for retries)
    500, 502, 503, 504,  # All server errors
    520, 521, 522, 523, 524  # Cloudflare errors
]

HTTPERROR_ALLOWED_CODES = [
    403,  # Forbidden (often permanent)
    404,  # Not Found (permanent)
    410,  # Gone (permanent deletion)
    418,  # I'm a teapot (sometimes used as soft block)
    451   # Unavailable for Legal Reasons
]

DOWNLOAD_TIMEOUT = 30
REQUEST_TIMEOUT = 30
DNS_RESOLVER = 'scrapy.resolver.CachingThreadedResolver'
DNSCACHE_ENABLED = True
DNS_TIMEOUT = 30

EXTENSIONS = {
    'scrapy.extensions.telnet.TelnetConsole': None,
}

#COOKIES_ENABLED = True  # Sometimes helps with Cloudflare

DOWNLOADER_MIDDLEWARES = {
    # Disable default UserAgentMiddleware so we can inject our own
    'scrapy.downloadermiddlewares.useragent.UserAgentMiddleware': None,

    # Enforce allowed domains early
    'scrapy.downloadermiddlewares.offsite.OffsiteMiddleware': 50,

    # Optional: Custom URL-blocking logic
    'scraping.middlewares.BlockUrlsMiddleware': 100,

    # Proxy handling
    'scraping.middlewares.CustomProxyMiddleware': 300,  # must precede HttpProxyMiddleware
    'scrapy.downloadermiddlewares.httpproxy.HttpProxyMiddleware': 310,

    # User-Agent must come before headers and robots
    'scraping.middlewares.RandomUserAgentMiddleware': 400,
    'scrapy.downloadermiddlewares.defaultheaders.DefaultHeadersMiddleware': 410,

    # Robots.txt processing (after headers, before redirects)
    'scrapy.downloadermiddlewares.robotstxt.RobotsTxtMiddleware': 420,
    # Optional: override with a lenient robots.txt handler
    # 'scraping.middlewares.LenientRobotsTxtMiddleware': 420,

    # Retry should be after all error-prone custom logic
    'scrapy.downloadermiddlewares.retry.RetryMiddleware': 500,
    # Optional: Log retries or custom errors
    # 'scraping.middlewares.ErrorLoggerMiddleware': 510,

    # Meta refresh and redirects
    'scrapy.downloadermiddlewares.redirect.MetaRefreshMiddleware': 580,
    'scrapy.downloadermiddlewares.redirect.RedirectMiddleware': 590,

    # Compression and cookies
    'scrapy.downloadermiddlewares.httpcompression.HttpCompressionMiddleware': 600,
    'scrapy.downloadermiddlewares.cookies.CookiesMiddleware': 610,

    # Stats collector
    'scrapy.downloadermiddlewares.stats.DownloaderStats': 700,

    # HTTP cache should come last
    'scrapy.downloadermiddlewares.httpcache.HttpCacheMiddleware': 900,
}


PREMIUM_PROXY_ADDRESS = "http://d17a5451452e91ba5a1224f94333c272420ce33c:@api.zenrows.com:8001"
CHEAP_PROXY_ADDRESS = "http://customer-barkem_fINiF-cc-au:Horriblenanny12+@pr.oxylabs.io:7777"

TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
FEED_EXPORT_ENCODING = "utf-8"
#SSL_VERIFY = False
#DOWNLOADER_CLIENTCONTEXTFACTORY = 'scraping.ssl_context.UnsafeContextFactory'


