DOWNLOADER_MIDDLEWARES = {
    'yellowpages.middlewares.SingleProxyMiddleware': 350,
    'yellowpages.middlewares.RandomUserAgentMiddleware': 400,
    'scrapy.downloadermiddlewares.httpproxy.HttpProxyMiddleware': 110,
}
ITEM_PIPELINES = {
    'yellowpages.pipelines.YellowPagesPipeline': 300,
}
