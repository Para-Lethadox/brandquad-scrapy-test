import os


BOT_NAME = "alkoteka"

SPIDER_MODULES = ["alkoteka.spiders"]
NEWSPIDER_MODULE = "alkoteka.spiders"

ROBOTSTXT_OBEY = False

CONCURRENT_REQUESTS = 8
DOWNLOAD_DELAY = 0.5

DEFAULT_REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/121.0 Safari/537.36"
)

ITEM_PIPELINES = {
    "alkoteka.pipelines.AlkotekaPipeline": 300,
}

DOWNLOADER_MIDDLEWARES = {
    # "alkoteka.middlewares.RandomProxyMiddleware": 350,
}

FEED_EXPORT_ENCODING = "utf-8"

PROXY_LIST_FILE = os.environ.get("PROXY_LIST_FILE", "proxies.txt")
PROXY_LIST = []
# Délai en secondes avant de considérer un proxy en échec (bascule au suivant)
PROXY_TIMEOUT = 1

REGION_COOKIE_NAME = os.environ.get("REGION_COOKIE_NAME")
REGION_COOKIE_VALUE = os.environ.get("REGION_COOKIE_VALUE")

