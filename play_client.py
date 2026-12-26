import asyncio
import logging
from typing import Awaitable, Callable, Dict, Iterable, Iterator, List, Optional, TypeVar, Union

from google_play_scraper import (
    AppDetails, GooglePlayClient, GooglePlayError, HttpStatusError, NetworkError, QuotaExceeded,
)

from proxy import ProxyManager, proxy_manager

logger = logging.getLogger(__name__)

T = TypeVar("T")
Call = Callable[[GooglePlayClient], Awaitable[T]]

# Calls that run at the same time, through all proxies together
MAX_PARALLEL_CALLS = 5

# Seconds to wait for Google. The slowest answers take about 2, and with the default of the scraper,
# 30, each proxy that does not answer would hold up a call for that long
TIMEOUT = 10

# How often a request is repeated after a timeout, a lost connection or a server error, when there
# is no other proxy to try
RETRIES = 2


def _can_retry(error: object) -> bool:
    """Whether another proxy can help. A missing app, for example, is missing for all of them."""
    if isinstance(error, HttpStatusError):
        return error.status_code in (403, 407) or not 400 <= error.status_code < 500
    return isinstance(error, (NetworkError, QuotaExceeded))


class PlayClient:
    """
    Runs calls to Google Play: limits how many are parallel and retries through other proxies.

    There is one scraper client for each proxy, which keeps its connections between calls.
    """

    def __init__(self, proxies: ProxyManager):
        self._proxies = proxies
        self._clients: Dict[Optional[str], GooglePlayClient] = {}
        self._slots = asyncio.Semaphore(MAX_PARALLEL_CALLS)

    async def call(self, call: Call[T]) -> T:
        """Run one call. Raises the last error when no proxy works."""
        last_error = None
        for proxy in self._proxies_to_try():
            try:
                async with self._slots:
                    result = await call(self._client(proxy))
            except GooglePlayError as error:
                if not _can_retry(error):
                    raise
                last_error = error
                self._mark_failed(proxy, error)
            else:
                self._proxies.mark_working(proxy)
                return result
        raise last_error

    async def call_all(self, calls: Iterable[Call[T]]) -> List[Union[T, GooglePlayError]]:
        """
        Run calls in parallel. The result has the error in place of a call that failed.

        When Google blocks the requests or does not answer, the calls that have not started yet get
        the same error. More requests would only make a block longer, and without a connection each
        call would first wait for all its attempts.
        """
        slots = asyncio.Semaphore(MAX_PARALLEL_CALLS)
        stop: Union[NetworkError, QuotaExceeded, None] = None

        async def run(call: Call[T]) -> Union[T, GooglePlayError]:
            nonlocal stop
            async with slots:
                if stop:
                    return stop
                try:
                    return await self.call(call)
                except GooglePlayError as error:
                    if isinstance(error, (NetworkError, QuotaExceeded)):
                        stop = stop or error
                    return error

        return await asyncio.gather(*(run(call) for call in calls))

    async def apps(
            self, app_ids: List[str], country: str, language: str
    ) -> List[Union[AppDetails, GooglePlayError]]:
        """
        Get the details of several apps with as few requests as possible.

        The scraper returns errors in place of the apps instead of raising them, so only the
        apps that failed are requested again through another proxy.
        """
        results: Dict[str, Union[AppDetails, GooglePlayError]] = {}
        pending = list(dict.fromkeys(app_ids))
        for proxy in self._proxies_to_try():
            async with self._slots:
                answers = await self._client(proxy).aapps(pending, lang=language, country=country)
            results.update(zip(pending, answers))
            pending = [app_id for app_id in pending if _can_retry(results[app_id])]
            if not pending:
                self._proxies.mark_working(proxy)
                break
            self._mark_failed(proxy, results[pending[0]])
        return [results[app_id] for app_id in app_ids]

    def _client(self, proxy: Optional[Dict[str, str]]) -> GooglePlayClient:
        key = proxy["https"] if proxy else None
        if key not in self._clients:
            has_other_proxies = len(self._proxies.proxies) > 1
            self._clients[key] = GooglePlayClient(
                proxies=proxy, timeout=TIMEOUT, retries=0 if has_other_proxies else RETRIES
            )
        return self._clients[key]

    def _proxies_to_try(self) -> Iterator[Optional[Dict[str, str]]]:
        """Each proxy once in random order, or a single None without proxies."""
        if not self._proxies.has_proxies:
            yield None
            return
        tried = set()
        for _ in self._proxies.proxies:
            proxy = self._proxies.get_random_proxy(exclude=tried)
            tried.add(proxy["https"])
            yield proxy

    def _mark_failed(self, proxy: Optional[Dict[str, str]], error: object) -> None:
        if proxy:
            self._proxies.mark_failed(proxy)
            logger.warning(f"Request failed with proxy: {error}")


# Global client instance
play_client = PlayClient(proxy_manager)
