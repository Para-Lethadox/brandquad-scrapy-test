import os
import random
from typing import List

from scrapy import signals
from scrapy.exceptions import NotConfigured
from scrapy.http import Request


# Exceptions pour lesquelles on bascule sur le proxy suivant
def _is_retryable_proxy_error(exception):
    from twisted.internet.error import TCPTimedOutError, ConnectError, ConnectionRefusedError
    try:
        from scrapy.core.downloader.handlers.http11 import TunnelError
    except ImportError:
        TunnelError = type("TunnelError", (), {})
    return isinstance(
        exception,
        (TCPTimedOutError, ConnectError, ConnectionRefusedError, TunnelError),
    )


class RandomProxyMiddleware:
    """
    This middleware does not work at the moment.
    """

    def __init__(self, proxies: List[str], timeout: float = 15.0) -> None:
        self.proxies = proxies
        self.timeout = timeout

    @classmethod
    def from_crawler(cls, crawler):
        settings = crawler.settings

        proxy_list: List[str] = []

        proxy_list_file = settings.get("PROXY_LIST_FILE", "proxies.txt")
        if proxy_list_file and os.path.exists(proxy_list_file):
            with open(proxy_list_file, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        proxy_list.append(line)

        if not proxy_list:
            proxy_list = settings.getlist("PROXY_LIST", [])

        proxy_list = [p for p in proxy_list if p]
        if not proxy_list:
            raise NotConfigured("Aucun proxy défini pour RandomProxyMiddleware")

        timeout = float(settings.get("PROXY_TIMEOUT", 15))
        mw = cls(proxy_list, timeout=timeout)
        crawler.signals.connect(mw.spider_opened, signal=signals.spider_opened)
        return mw

    def spider_opened(self, spider):
        spider.logger.info(
            "RandomProxyMiddleware activé avec %d proxy(s), timeout=%ss par proxy",
            len(self.proxies),
            self.timeout,
        )

    def process_request(self, request: Request, spider):
        proxy_tried = request.meta.get("proxy_tried") or []
        available = [p for p in self.proxies if p not in proxy_tried]

        if available:
            proxy = random.choice(available)
            request.meta["proxy"] = proxy
            request.meta["proxy_tried"] = proxy_tried + [proxy]
            request.meta["download_timeout"] = self.timeout
        else:
            # Liste épuisée : on enlève le proxy pour tenter en direct
            request.meta.pop("proxy", None)
            request.meta.pop("proxy_tried", None)
            spider.logger.debug(
                "Tous les proxies épuisés pour %s, tentative sans proxy",
                request.url[:80],
            )

    def process_exception(self, request, exception, spider):
        if not _is_retryable_proxy_error(exception):
            return None

        proxy_tried = request.meta.get("proxy_tried") or []
        if len(proxy_tried) >= len(self.proxies):
            spider.logger.warning(
                "Proxy list exhausted for %s after %d attempts, giving up",
                request.url[:80],
                len(proxy_tried),
            )
            return None

        spider.logger.debug(
            "Proxy failed (%s), trying next (%d/%d already tried)",
            type(exception).__name__,
            len(proxy_tried),
            len(self.proxies),
        )
        return request.replace(dont_filter=True)

