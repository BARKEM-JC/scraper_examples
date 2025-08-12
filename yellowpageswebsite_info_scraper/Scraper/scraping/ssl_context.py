import ssl
from scrapy.core.downloader.contextfactory import BrowserLikeContextFactory

class UnsafeContextFactory(BrowserLikeContextFactory):
    def _getSSLContext(self, hostname=None):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
